"""对比不同 VAD 切段参数对延迟和转写效果的影响。

录一段带自然停顿的英文(TTS + WASAPI loopback),用 5 组 VAD 配置跑同一段音频,
对比切段行为和 STT 转写结果,直观显示参数对延迟/质量的权衡。

用法:
    .venv\\Scripts\\python.exe -u tools\\compare_vad_params.py

输出:对比表,每组配置一行,包含段数 / 段长分布 / 首段延迟 / 完整转写文本。
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.models.data import AudioChunk, SpeechSegment
from app.vad.silero import create_vad
from app.vad.segment import SpeechSegmentBuilder

SAMPLE_RATE = 16000
TEST_TEXT = (
    "The quick brown fox jumps over the lazy dog. "
    "This is a longer sentence, with several clauses, "
    "separated by commas, to test how the VAD handles natural pauses. "
    "The cat sat on the mat. Then it jumped down."
)
WAV_PATH = ROOT / "logs" / "vad_compare.wav"


def record_tts_audio() -> np.ndarray:
    """用 Windows TTS + WASAPI loopback 录一段带停顿的英文。"""
    if WAV_PATH.exists() and WAV_PATH.stat().st_size > 0:
        print(f"使用已存在的录音: {WAV_PATH}", flush=True)
        with wave.open(str(WAV_PATH), "rb") as wf:
            assert wf.getframerate() == SAMPLE_RATE, f"采样率不匹配: {wf.getframerate()}"
            raw = wf.readframes(wf.getnframes())
        return np.frombuffer(raw, dtype=np.int16)

    print(f"录制 TTS 测试音频(约 {len(TEST_TEXT)//10} 秒)...", flush=True)
    cmd = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$s.Volume = 100; $s.Rate = 0; "
        f"$s.Speak('{TEST_TEXT}')"
    )
    sp = subprocess.Popen(
        ["powershell", "-NoProfile", "-Command", cmd],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, text=True,
    )

    from app.audio.buffer import AudioBuffer
    from app.audio.capture import WasapiLoopbackCapture

    cap = WasapiLoopbackCapture(sample_rate=SAMPLE_RATE, channels=1)
    buf = AudioBuffer(sample_rate=SAMPLE_RATE, chunk_duration=1.0, channels=1)
    cap.open()
    chunks: list[AudioChunk] = []
    # 固定录 12 秒:覆盖 TTS 播放 + 末尾停顿;之后等 TTS 进程退出
    deadline = time.time() + 12
    while time.time() < deadline:
        try:
            frames = cap.read_frames(SAMPLE_RATE)
        except Exception as exc:
            print(f"record error: {exc}")
            break
        chunks.extend(buf.feed(frames))
    sp.wait(timeout=10)
    chunks.extend(buf.flush())
    cap.close()
    pcm = np.concatenate([c.pcm for c in chunks])

    WAV_PATH.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(WAV_PATH), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(pcm.tobytes())
    print(f"保存录音: {WAV_PATH} ({pcm.shape[0]/SAMPLE_RATE:.1f}s)", flush=True)
    return pcm


def feed_chunks(pcm: np.ndarray) -> list[AudioChunk]:
    """把整段 int16 PCM 切成 1 秒 AudioChunk 喂给 VAD。"""
    chunk_samples = SAMPLE_RATE  # 1 秒
    out = []
    for i in range(0, len(pcm), chunk_samples):
        block = pcm[i : i + chunk_samples]
        if len(block) < chunk_samples:
            block = np.concatenate([block, np.zeros(chunk_samples - len(block), dtype=np.int16)])
        out.append(AudioChunk(pcm=block, sample_rate=SAMPLE_RATE, duration=1.0))
    return out


def run_vad(pcm: np.ndarray, max_silence_ms: int, min_speech_ms: int,
            max_segment_ms: int) -> tuple[list[SpeechSegment], dict]:
    """跑 VAD,返回 (segments, 统计信息)。"""
    vad = create_vad(enabled=True, threshold=0.5, sample_rate=SAMPLE_RATE)
    builder = SpeechSegmentBuilder(
        vad=vad,
        sample_rate=SAMPLE_RATE,
        min_speech_ms=min_speech_ms,
        max_silence_ms=max_silence_ms,
        padding_ms=300,
        max_segment_ms=max_segment_ms,
    )
    chunks = feed_chunks(pcm)
    segs: list[SpeechSegment] = []
    for ch in chunks:
        seg = builder.feed(ch)
        if seg is not None:
            segs.append(seg)
    flushed = builder.flush()
    if flushed is not None:
        segs.append(flushed)

    if not segs:
        return segs, {"n": 0, "avg_dur": 0.0, "max_dur": 0.0, "first_dur": 0.0}

    durs = [s.pcm.shape[0] / s.sample_rate for s in segs]
    return segs, {
        "n": len(segs),
        "avg_dur": float(np.mean(durs)),
        "max_dur": float(np.max(durs)),
        "first_dur": durs[0],
        "total_dur": float(np.sum(durs)),
    }


def run_stt(segs: list[SpeechSegment]) -> tuple[list[str], float]:
    """对每个 segment 跑 faster-whisper 转写,返回 (texts, 总耗时秒)。"""
    if not segs:
        return [], 0.0
    from faster_whisper import WhisperModel
    m = WhisperModel(
        "models/faster-whisper-small.en",
        device="cuda", compute_type="float16",
    )
    texts: list[str] = []
    total_t = 0.0
    for s in segs:
        t0 = time.time()
        out, _info = m.transcribe(
            (s.pcm.astype(np.float32) / 32768.0),
            language="en", beam_size=5,
            vad_filter=False, condition_on_previous_text=False,
        )
        text = " ".join(x.text.strip() for x in out if x.text).strip()
        total_t += time.time() - t0
        texts.append(text)
    return texts, total_t


# ---- 配置 ---------------------------------------------------------- #
CONFIGS = [
    # (name, max_silence_ms, min_speech_ms, max_segment_ms)
    ("aggressive (200/100/4s)",   200, 100, 4000),
    ("snappy     (300/150/6s)",   300, 150, 6000),
    ("default    (600/250/8s)",   600, 250, 8000),
    ("patient    (900/300/10s)",  900, 300, 10000),
    ("conservative(1200/400/15s)", 1200, 400, 15000),
]


def main() -> int:
    pcm = record_tts_audio()
    total_audio_s = pcm.shape[0] / SAMPLE_RATE
    print(f"\n测试音频总长: {total_audio_s:.1f}s")
    print("=" * 90)

    results = []
    for name, ms, msp, mx in CONFIGS:
        print(f"\n>>> {name}", flush=True)
        segs, stats = run_vad(pcm, ms, msp, mx)
        print(f"  VAD: n={stats['n']}  avg={stats['avg_dur']:.2f}s  max={stats['max_dur']:.2f}s  first={stats['first_dur']:.2f}s")

        texts, stt_total = run_stt(segs)
        full = " ".join(texts)
        results.append({
            "name": name,
            "stats": stats,
            "texts": texts,
            "stt_total": stt_total,
            "full": full,
        })
        for i, t in enumerate(texts, 1):
            print(f"    [{i}] {t!r}")
        print(f"    full: {full!r}")
        print(f"    STT total: {stt_total:.2f}s")

    # ---- 汇总对比表 ---- #
    print("\n" + "=" * 90)
    print("对比汇总")
    print("=" * 90)
    header = f"{'配置':<32} {'段数':>4} {'首段延迟':>8} {'最长段':>8} {'STT总时':>8} {'完整文本'}"
    print(header)
    print("-" * 90)
    for r in results:
        s = r["stats"]
        first = f"{s['first_dur']:.2f}s" if s["n"] > 0 else "-"
        mx = f"{s['max_dur']:.2f}s" if s["n"] > 0 else "-"
        full = r["full"].replace("\n", " ")[:50]
        print(f"{r['name']:<32} {s['n']:>4} {first:>8} {mx:>8} {r['stt_total']:>7.2f}s  {full}...")

    print("\n" + "=" * 90)
    print("参数建议")
    print("=" * 90)
    print("- 如果你感觉字幕延迟大:把 max_silence_ms 从 600 降到 300~400,首段延迟可减少 200~400ms")
    print("- 如果字幕被切碎(一句话断成两行):把 max_silence_ms 调回 800~1000")
    print("- 如果想再激进:max_segment_ms 从 8000 降到 5000,避免单段过长导致 STT 卡")
    print("- 任何修改都建议改 config/config.yaml 的 vad.* 字段,然后重跑本脚本验证")
    return 0


if __name__ == "__main__":
    sys.exit(main())