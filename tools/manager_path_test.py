"""对照实验:同样 4 秒音频,分别走两种路径,看是否 vad_filter 是元凶。"""

from __future__ import annotations

import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SR = 16000
N = SR * 4
t = np.linspace(0, 4.0, N, dtype=np.float32)
audio = (
    0.3 * np.sin(2 * np.pi * 200 * t)
    + 0.15 * np.sin(2 * np.pi * 400 * t)
    + 0.02 * np.random.default_rng(0).standard_normal(N).astype(np.float32)
).astype(np.float32)

# 模拟 app/models/data/SpeechSegment
from app.models.data import SpeechSegment
seg = SpeechSegment(
    pcm=(np.clip(audio * 32768.0, -32768, 32767).astype(np.int16)),
    sample_rate=SR,
    start_time=0.0,
    end_time=4.0,
)


def path_a_direct_vad_off() -> None:
    print("\n=== A: WhisperModel 直接调,vad_filter=False,cuda,float16 ===", flush=True)
    from faster_whisper import WhisperModel
    t0 = time.time()
    m = WhisperModel("models/faster-whisper-small.en", device="cuda", compute_type="float16")
    print(f"  load: {time.time() - t0:.2f}s", flush=True)
    t0 = time.time()
    segs, info = m.transcribe(audio, language="en", beam_size=5,
                              vad_filter=False, condition_on_previous_text=False)
    text = " ".join(s.text.strip() for s in segs if s.text).strip()
    print(f"  transcribe: {time.time() - t0:.2f}s  text={text!r}", flush=True)


def path_b_manager_vad_on() -> None:
    print("\n=== B: WhisperModelManager,内部 vad_filter=True,cuda,float16 ===", flush=True)
    from app.stt.manager import WhisperModelManager
    mgr = WhisperModelManager(
        model_name="models/faster-whisper-small.en",
        device="cuda", compute_type="float16",
        beam_size=5, language="en", cpu_threads=0,
    )
    t0 = time.time()
    mgr.provider  # 触发加载
    print(f"  load: {time.time() - t0:.2f}s", flush=True)
    t0 = time.time()
    result = mgr.transcribe(seg)
    print(f"  transcribe: {time.time() - t0:.2f}s  result={result}", flush=True)


def path_c_manager_vad_off() -> None:
    print("\n=== C: WhisperModelManager 改 vad_filter=False(模拟代码修复) ===", flush=True)
    from app.stt.manager import WhisperModelManager
    from app.stt.whisper import FasterWhisperProvider

    # 临时 monkey-patch 关闭 vad_filter
    orig = FasterWhisperProvider.transcribe
    def patched(self, segment):
        audio = segment.pcm.astype(np.float32) / 32768.0
        if audio.size == 0 or float(np.sqrt(np.mean(audio ** 2))) < 0.005:
            return None
        segs, info = self._model.transcribe(
            audio, language=self.language, beam_size=self.beam_size,
            vad_filter=False, condition_on_previous_text=False,
        )
        text = " ".join(s.text.strip() for s in segs if s.text).strip()
        if not text:
            return None
        from app.models.data import RecognitionResult
        return RecognitionResult(
            text=text, language=getattr(info, "language", self.language) or self.language,
            confidence=float(getattr(info, "language_probability", 0.0) or 0.0),
            begin_time=segment.start_time, end_time=segment.end_time,
        )
    FasterWhisperProvider.transcribe = patched
    try:
        mgr = WhisperModelManager(
            model_name="models/faster-whisper-small.en",
            device="cuda", compute_type="float16",
            beam_size=5, language="en", cpu_threads=0,
        )
        t0 = time.time()
        mgr.provider
        print(f"  load: {time.time() - t0:.2f}s", flush=True)
        t0 = time.time()
        result = mgr.transcribe(seg)
        print(f"  transcribe: {time.time() - t0:.2f}s  result={result}", flush=True)
    finally:
        FasterWhisperProvider.transcribe = orig


if __name__ == "__main__":
    path_a_direct_vad_off()
    path_b_manager_vad_on()
    path_c_manager_vad_off()