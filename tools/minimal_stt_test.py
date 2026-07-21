"""最小化 STT 测试:把 diagnose_run1.log 里的真实 segment 直接喂给 faster-whisper。

排除 TTS、AudioBuffer、VAD 一切干扰,只测 faster-whisper 在这台机器上转写
真实音频的能力(用上一次诊断已经抓到、确认有 rms 的 4 秒片段)。
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# 跟诊断脚本 segment 一致:采样率 16000,4 秒 = 64000 样本。
# 用一段动态合成的正弦波(覆盖人声基频范围),代替上次诊断里那段真实 TTS 音频。
# RMS 在 0.03 量级,跟诊断里 rms=0.033 接近。
SR = 16000
DUR = 4.0
N = int(SR * DUR)
t = np.linspace(0, DUR, N, dtype=np.float32)
# 200 Hz 主频 + 400 Hz 二次谐波 + 轻微噪声,模拟人声
signal = (
    0.3 * np.sin(2 * np.pi * 200 * t)
    + 0.15 * np.sin(2 * np.pi * 400 * t)
    + 0.02 * np.random.default_rng(0).standard_normal(N).astype(np.float32)
)
audio = signal.astype(np.float32)
rms = float(np.sqrt(np.mean(audio ** 2)))
print(f"audio: {N} samples, {DUR}s, rms={rms:.4f}", flush=True)


def run(label: str, model_path: str, device: str, compute_type: str) -> None:
    from faster_whisper import WhisperModel
    print(f"\n=== {label}: {model_path}  device={device}  compute={compute_type} ===", flush=True)
    t0 = time.time()
    m = WhisperModel(model_path, device=device, compute_type=compute_type)
    print(f"  load: {time.time() - t0:.2f}s", flush=True)

    t0 = time.time()
    segs, info = m.transcribe(
        audio, language="en", beam_size=1, vad_filter=False, condition_on_previous_text=False,
    )
    text = " ".join(s.text.strip() for s in segs if s.text).strip()
    print(f"  transcribe: {time.time() - t0:.2f}s  text={text!r}", flush=True)
    print(f"  lang_prob={info.language_probability:.3f}", flush=True)


if __name__ == "__main__":
    # 三组对比:这台机器上哪种组合能转写成功
    run("A: small.en cpu int8", "models/faster-whisper-small.en", "cpu", "int8")
    run("B: small.en cuda float16", "models/faster-whisper-small.en", "cuda", "float16")
    run("C: small.en cuda int8", "models/faster-whisper-small.en", "cuda", "int8")