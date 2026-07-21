"""Live Translator 分步诊断工具。

不依赖项目 import,直接使用 soundcard / numpy / torch / faster_whisper,避免 logging
配置和循环导入干扰诊断输出。

子命令:
    list     列出所有可用的播放设备与 loopback 设备(用于核对"远程音频"是否真的存在)
    audio    连续 N 秒抓取 loopback,逐次打印返回帧数 / RMS / 是否阻塞(关键诊断)
    vad      audio + SileroVAD:每次抓到的 1 秒帧是否被判为语音
    stt      audio + faster-whisper:把捕获到的语音段送进去转写,看 GPU/CPU 是否真在跑
    pipeline 不开 GUI,直接复用 app.engine.Pipeline,跑 15 秒看是否产出字幕

用法示例(请用项目根的 venv):
    .venv\\Scripts\\python.exe tools\\diagnose.py list
    .venv\\Scripts\\python.exe tools\\diagnose.py audio --seconds 8
    .venv\\Scripts\\python.exe tools\\diagnose.py vad  --seconds 12
    .venv\\Scripts\\python.exe tools\\diagnose.py stt  --seconds 20
    .venv\\Scripts\\python.exe tools\\diagnose.py pipeline --seconds 15
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np

# ---- 让脚本可以直接被 .venv 下的 python 运行,而 PYTHONPATH 未必含项目根 ---- #
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def _print_device_list() -> None:
    import soundcard as sc

    print("=" * 70)
    print("Speakers (输出设备):")
    print("=" * 70)
    for sp in sc.all_speakers():
        marker = " *default*" if sp.is_default else ""
        print(f"  [{sp.id}] {sp.name}  ch={sp.channels}{marker}")

    print()
    print("=" * 70)
    print("Loopback microphones (可抓取的回环设备):")
    print("=" * 70)
    for mic in sc.all_microphones(include_loopback=True):
        if getattr(mic, "isloopback", None):
            print(f"  [{mic.id}] {mic.name}  ch={mic.channels}")


def _pick_loopback(device_name: str | None):
    """根据 --device 参数挑选 loopback 设备;None 表示使用默认扬声器的回环。"""
    import soundcard as sc

    if device_name is None:
        sp = sc.default_speaker()
        return sc.get_microphone(id=sp.id, include_loopback=True)
    for mic in sc.all_microphones(include_loopback=True):
        if getattr(mic, "isloopback", None) and mic.name == device_name:
            return mic
    raise SystemExit(f"找不到名为 '{device_name}' 的 loopback 设备,请先 list")


def cmd_list(_args: argparse.Namespace) -> int:
    _print_device_list()
    return 0


def cmd_audio(args: argparse.Namespace) -> int:
    """关键诊断:每次 record(numframes=16000) 是否真的返回?返回了多少帧?"""
    import soundcard as sc  # noqa: F401  (warm import)

    device = _pick_loopback(args.device)
    print(f"[audio] device: {device.name}  rate={args.sample_rate}  "
          f"frames_per_read={args.sample_rate}")

    sr = args.sample_rate
    frames_per_read = sr  # 与生产代码一致:1 秒 = 16000 帧

    total_chunks = 0
    start = time.time()
    deadline = start + args.seconds

    for i in range(args.iterations):
        if time.time() >= deadline:
            break
        t0 = time.time()
        try:
            frames = device.record(numframes=frames_per_read, samplerate=sr)
        except Exception as exc:  # noqa: BLE001
            print(f"[audio] iter={i}  EXC: {exc!r}")
            return 2
        elapsed = time.time() - t0
        arr = np.asarray(frames, dtype=np.float32).reshape(-1)
        n = arr.shape[0]
        rms = float(np.sqrt(np.mean(arr ** 2))) if n else 0.0
        peak = float(np.max(np.abs(arr))) if n else 0.0
        total_chunks += 1
        flag = ""
        if elapsed > 1.5:
            flag = "  <-- 慢(>1.5s,可能阻塞)"
        if n < frames_per_read:
            flag += f"  <-- 帧数不足({n}/{frames_per_read})"
        if rms < 1e-4:
            flag += "  <-- 静音/无信号"
        print(f"[audio] iter={i:02d}  t={elapsed:5.2f}s  n={n:5d}  "
              f"rms={rms:.5f}  peak={peak:.5f}{flag}")

    dur = time.time() - start
    print(f"[audio] DONE  iterations={total_chunks}  wall={dur:.2f}s  "
          f"expected~{args.iterations}s")
    if total_chunks < max(1, args.iterations - 2):
        print("[audio] !! 实际抓取次数明显少于预期 → record() 在阻塞")
    return 0


def cmd_vad(args: argparse.Namespace) -> int:
    """音频采集 + SileroVAD:验证每次 1 秒 chunk 的语音判定。"""
    device = _pick_loopback(args.device)
    print(f"[vad] device: {device.name}")

    # 复用项目里的 SileroVAD,保证判定逻辑一致
    from app.vad.silero import SileroVad
    from app.models.data import AudioChunk

    vad = SileroVad(threshold=args.threshold, sample_rate=args.sample_rate)

    speech_chunks = 0
    silence_chunks = 0
    start = time.time()
    deadline = start + args.seconds

    i = 0
    while time.time() < deadline:
        t0 = time.time()
        frames = device.record(numframes=args.sample_rate, samplerate=args.sample_rate)
        elapsed = time.time() - t0
        arr = np.asarray(frames, dtype=np.float32).reshape(-1)
        rms = float(np.sqrt(np.mean(arr ** 2))) if arr.size else 0.0
        pcm = np.clip(arr * 32768.0, -32768, 32767).astype(np.int16)
        chunk = AudioChunk(pcm=pcm, sample_rate=args.sample_rate, duration=1.0)
        try:
            is_speech = vad.is_speech(chunk)
        except Exception as exc:  # noqa: BLE001
            print(f"[vad] iter={i}  EXC: {exc!r}")
            return 3
        if is_speech:
            speech_chunks += 1
            print(f"[vad] iter={i:02d}  t={elapsed:5.2f}s  rms={rms:.4f}  speech=True")
        else:
            silence_chunks += 1
            if i % 5 == 0:
                print(f"[vad] iter={i:02d}  t={elapsed:5.2f}s  rms={rms:.4f}  speech=False")
        i += 1
    print(f"[vad] DONE  speech={speech_chunks}  silence={silence_chunks}")
    return 0


def cmd_stt(args: argparse.Namespace) -> int:
    """音频采集 + VAD + faster-whisper:验证识别流水线是否真在 GPU/CPU 上跑。"""
    device = _pick_loopback(args.device)
    print(f"[stt] device: {device.name}  model={args.model}")

    from faster_whisper import WhisperModel
    from app.vad.silero import SileroVad
    from app.models.data import AudioChunk

    vad = SileroVad(threshold=args.threshold, sample_rate=args.sample_rate)
    print("[stt] loading whisper...")
    t0 = time.time()
    model = WhisperModel(
        args.model,
        device=args.device,
        compute_type=args.compute_type,
        num_workers=1,
    )
    print(f"[stt] whisper loaded in {time.time() - t0:.1f}s")

    in_speech = False
    buf: list[np.ndarray] = []
    start = time.time()
    deadline = start + args.seconds
    i = 0
    last_print = 0.0

    while time.time() < deadline:
        frames = device.record(numframes=args.sample_rate, samplerate=args.sample_rate)
        arr = np.asarray(frames, dtype=np.float32).reshape(-1)
        rms = float(np.sqrt(np.mean(arr ** 2))) if arr.size else 0.0
        pcm = np.clip(arr * 32768.0, -32768, 32767).astype(np.int16)
        chunk = AudioChunk(pcm=pcm, sample_rate=args.sample_rate, duration=1.0)
        is_speech = vad.is_speech(chunk)

        now = time.time()
        if is_speech:
            buf.append(pcm)
            in_speech = True
            last_print = now
        else:
            if in_speech and (now - last_print) > 0.6:
                # silence gap reached → finalize
                audio = np.concatenate(buf).astype(np.float32) / 32768.0
                in_speech = False
                buf = []
                if audio.size == 0 or float(np.sqrt(np.mean(audio ** 2))) < 0.005:
                    continue
                t1 = time.time()
                segs, info = model.transcribe(
                    audio, language=args.language, beam_size=5,
                    vad_filter=True, condition_on_previous_text=False,
                )
                text = " ".join(s.text.strip() for s in segs if s.text).strip()
                print(f"[stt] iter={i}  segment={audio.size / args.sample_rate:.1f}s  "
                      f"transcribe={time.time() - t1:.2f}s  text='{text}'")
        i += 1

    print("[stt] DONE")
    return 0


def cmd_pipeline(args: argparse.Namespace) -> int:
    """端到端跑 Pipeline 线程,不开 GUI,只看是否产出字幕。"""
    from PySide6.QtCore import QCoreApplication
    from app.config.manager import ConfigManager
    from app.engine.pipeline import Pipeline
    from app.overlay.bridge import OverlayBridge
    from app.storage.database import SQLiteManager

    cfg = ConfigManager(str(ROOT / "config" / "config.yaml")).config
    storage = SQLiteManager(
        db_path=cfg.history.db_path, max_records=cfg.history.max_records, enabled=False
    )
    bridge = OverlayBridge()
    seen: list[str] = []

    def on_log(s: str) -> None:
        print(f"[pipe] LOG  {s}", flush=True)

    def on_status(s: str) -> None:
        print(f"[pipe] STAT {s}", flush=True)

    pipeline = Pipeline(config=cfg, bridge=bridge, storage=storage,
                        on_log=on_log, on_status=on_status)

    # 桥接 overlay 输出 → 命令行可见
    orig_push = bridge.push

    def _push(item):  # type: ignore[no-redef]
        seen.append(item.original)
        print(f"[pipe] SUB  {item.original!r}  →  {item.translated!r}", flush=True)
        orig_push(item)
    bridge.push = _push  # type: ignore[assignment]

    # Qt 必须有 QCoreApplication 才能让 OverlayBridge 的信号投递不崩
    app = QCoreApplication.instance() or QCoreApplication(sys.argv)

    pipeline.start()
    try:
        time.sleep(args.seconds)
    finally:
        pipeline.stop()

    print(f"[pipe] DONE  segments={len(seen)}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Live Translator 分步诊断")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list", help="列出所有播放与 loopback 设备")

    pa = sub.add_parser("audio", help="只测音频采集,打印每次 record() 耗时与帧数")
    pa.add_argument("--device", default=None, help="loopback 设备名(默认=默认扬声器回环)")
    pa.add_argument("--seconds", type=float, default=8.0)
    pa.add_argument("--iterations", type=int, default=10)
    pa.add_argument("--sample-rate", type=int, default=16000)
    pa.set_defaults(func=cmd_audio)

    pv = sub.add_parser("vad", help="采集 + VAD 判定")
    pv.add_argument("--device", default=None)
    pv.add_argument("--seconds", type=float, default=12.0)
    pv.add_argument("--sample-rate", type=int, default=16000)
    pv.add_argument("--threshold", type=float, default=0.5)
    pv.set_defaults(func=cmd_vad)

    ps = sub.add_parser("stt", help="采集 + VAD + Whisper 转写")
    ps.add_argument("--device", default=None)
    ps.add_argument("--seconds", type=float, default=20.0)
    ps.add_argument("--sample-rate", type=int, default=16000)
    ps.add_argument("--threshold", type=float, default=0.5)
    ps.add_argument("--model", default="large-v3")
    ps.add_argument("--device-cuda", dest="device", default="cuda",
                    choices=["cuda", "cpu"], help="推理设备")
    ps.add_argument("--compute-type", default="float16")
    ps.add_argument("--language", default="en")
    ps.set_defaults(func=cmd_stt)

    pp = sub.add_parser("pipeline", help="不开 GUI,只跑 Pipeline,看是否产出字幕")
    pp.add_argument("--seconds", type=float, default=15.0)
    pp.set_defaults(func=cmd_pipeline)

    return p


def main() -> int:
    args = build_parser().parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())