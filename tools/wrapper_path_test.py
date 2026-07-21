"""最终定位:真实 TTS 音频下,WhisperModel vs FasterWhisperProvider vs WhisperModelManager 谁卡。"""

from __future__ import annotations

import subprocess
import sys
import time
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "app"))

from app.audio.buffer import AudioBuffer
from app.audio.capture import WasapiLoopbackCapture
from app.config.manager import ConfigManager
from app.models.data import SpeechSegment


def start_tts():
    cmd = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$s.Volume = 100; $s.Rate = 0; "
        "$s.Speak('This is a live translator diagnostic test. The quick brown fox jumps over the lazy dog.')"
    )
    return subprocess.Popen(["powershell", "-NoProfile", "-Command", cmd],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, text=True)


def capture():
    cfg = ConfigManager().config
    cap = WasapiLoopbackCapture(
        sample_rate=cfg.audio.sample_rate, channels=cfg.audio.channels,
        device_index=cfg.audio.device_index,
    )
    buf = AudioBuffer(sample_rate=cfg.audio.sample_rate,
                       chunk_duration=cfg.audio.chunk_duration, channels=cfg.audio.channels)
    cap.open()
    sp = start_tts()
    time.sleep(0.25)
    chunks = []
    for _ in range(5):
        chunks.extend(buf.feed(cap.read_frames(cfg.audio.sample_rate * cfg.audio.chunk_duration)))
    chunks.extend(buf.flush())
    cap.close()
    sp.wait(timeout=10)
    return np.concatenate([c.pcm for c in chunks]), cfg.audio.sample_rate


def main():
    pcm, sr = capture()
    seg = SpeechSegment(pcm=pcm, sample_rate=sr, start_time=0.0, end_time=pcm.shape[0]/sr)
    print(f"captured: {pcm.shape[0]} samples, {pcm.shape[0]/sr:.2f}s, rms={float(np.sqrt(np.mean((pcm.astype(np.float32)/32768.0)**2))):.4f}", flush=True)

    # A: 直接 WhisperModel.transcribe
    from faster_whisper import WhisperModel
    m = WhisperModel("models/faster-whisper-small.en", device="cuda", compute_type="float16")
    audio_f32 = pcm.astype(np.float32) / 32768.0
    t0 = time.time()
    segs, info = m.transcribe(audio_f32, language="en", beam_size=5, vad_filter=False, condition_on_previous_text=False)
    text = " ".join(s.text.strip() for s in segs if s.text).strip()
    print(f"A WhisperModel direct: {time.time()-t0:.2f}s  text={text!r}", flush=True)

    # B: FasterWhisperProvider.transcribe(seg) - 单 provider 路径
    from app.stt.whisper import FasterWhisperProvider
    p = FasterWhisperProvider(
        model_name="models/faster-whisper-small.en",
        device="cuda", compute_type="float16",
        beam_size=5, language="en", cpu_threads=0,
    )
    p.initialize()
    t0 = time.time()
    res = p.transcribe(seg)
    print(f"B FasterWhisperProvider: {time.time()-t0:.2f}s  result={res}", flush=True)

    # C: WhisperModelManager.transcribe(seg) - 完整 manager 路径
    from app.stt.manager import WhisperModelManager
    mgr = WhisperModelManager(
        model_name="models/faster-whisper-small.en",
        device="cuda", compute_type="float16",
        beam_size=5, language="en", cpu_threads=0,
    )
    t0 = time.time()
    res = mgr.transcribe(seg)
    print(f"C WhisperModelManager: {time.time()-t0:.2f}s  result={res}", flush=True)


if __name__ == "__main__":
    main()