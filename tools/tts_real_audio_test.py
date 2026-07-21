"""关键对照:把真实 TTS 录音保存到 wav,直接调 WhisperModel 转写(不走任何 wrapper)。"""

from __future__ import annotations

import subprocess
import sys
import time
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def _start_tts(text: str) -> subprocess.Popen[str]:
    cmd = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$s.Volume = 100; $s.Rate = 0; "
        f"$s.Speak('{text}')"
    )
    return subprocess.Popen(
        ["powershell", "-NoProfile", "-Command", cmd],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, text=True,
    )


def main() -> None:
    from app.audio.buffer import AudioBuffer
    from app.audio.capture import WasapiLoopbackCapture
    from app.config.manager import ConfigManager

    cfg = ConfigManager().config
    cap = WasapiLoopbackCapture(
        sample_rate=cfg.audio.sample_rate,
        channels=cfg.audio.channels,
        device_index=cfg.audio.device_index,
    )
    buf = AudioBuffer(
        sample_rate=cfg.audio.sample_rate,
        chunk_duration=cfg.audio.chunk_duration,
        channels=cfg.audio.channels,
    )
    cap.open()
    print(f"opened: rate={cfg.audio.sample_rate}", flush=True)

    sp = _start_tts(
        "This is a live translator diagnostic test. The quick brown fox jumps over the lazy dog."
    )
    time.sleep(0.25)

    frames_per_read = int(cfg.audio.sample_rate * cfg.audio.chunk_duration)
    all_chunks = []
    for _ in range(5):
        frames = cap.read_frames(frames_per_read)
        all_chunks.extend(buf.feed(frames))
    all_chunks.extend(buf.flush())
    cap.close()
    sp.wait(timeout=10)

    pcm = np.concatenate([c.pcm for c in all_chunks])
    wav_path = ROOT / "logs" / "tts_capture.wav"
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(cfg.audio.sample_rate)
        wf.writeframes(pcm.tobytes())
    print(f"saved: {wav_path}  samples={pcm.shape[0]}  duration={pcm.shape[0]/cfg.audio.sample_rate:.2f}s", flush=True)

    # 直接 WhisperModel
    from faster_whisper import WhisperModel
    m = WhisperModel("models/faster-whisper-small.en", device="cuda", compute_type="float16")
    print(f"loaded: {time.time()-0:.0f}", flush=True)

    # 路径 1: 直接转写 numpy(不经过 int16 roundtrip)
    audio_f32 = pcm.astype(np.float32) / 32768.0
    t0 = time.time()
    print("path1 start (numpy f32 direct)...", flush=True)
    segs1, info1 = m.transcribe(audio_f32, language="en", beam_size=5,
                                 vad_filter=False, condition_on_previous_text=False)
    text1 = " ".join(s.text.strip() for s in segs1 if s.text).strip()
    print(f"path1 done: {time.time()-t0:.2f}s  text={text1!r}", flush=True)

    # 路径 2: 直接转写 wav 文件(走 file path)
    t0 = time.time()
    print("path2 start (wav file path)...", flush=True)
    segs2, info2 = m.transcribe(str(wav_path), language="en", beam_size=5,
                                 vad_filter=False, condition_on_previous_text=False)
    text2 = " ".join(s.text.strip() for s in segs2 if s.text).strip()
    print(f"path2 done: {time.time()-t0:.2f}s  text={text2!r}", flush=True)


if __name__ == "__main__":
    main()