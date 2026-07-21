"""Diagnose the live translator capture -> VAD -> Whisper path.

Run with:
    uv run python scripts/diagnose_pipeline.py --self-test
"""

from __future__ import annotations

import argparse
import math
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.audio.buffer import AudioBuffer
from app.audio.capture import WasapiLoopbackCapture
from app.config.manager import ConfigManager
from app.models.data import AudioChunk, SpeechSegment
from app.stt.manager import WhisperModelManager, gpu_info
from app.vad.segment import SpeechSegmentBuilder
from app.vad.silero import create_vad


def _rms_int16(pcm: np.ndarray) -> float:
    wav = pcm.astype(np.float32) / 32768.0
    return float(math.sqrt(float(np.mean(wav * wav)))) if wav.size else 0.0


def _peak_int16(pcm: np.ndarray) -> float:
    wav = pcm.astype(np.float32) / 32768.0
    return float(np.max(np.abs(wav))) if wav.size else 0.0


def _start_windows_speech(text: str) -> subprocess.Popen[str]:
    escaped = text.replace("'", "''")
    command = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$s.Volume = 100; "
        "$s.Rate = 0; "
        f"$s.Speak('{escaped}')"
    )
    return subprocess.Popen(
        ["powershell", "-NoProfile", "-Command", command],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        text=True,
    )


def capture_chunks(duration: float, self_test: bool) -> list[AudioChunk]:
    cfg = ConfigManager().config
    capture = WasapiLoopbackCapture(
        sample_rate=cfg.audio.sample_rate,
        channels=cfg.audio.channels,
        device_index=cfg.audio.device_index,
    )
    buffer = AudioBuffer(
        sample_rate=cfg.audio.sample_rate,
        chunk_duration=cfg.audio.chunk_duration,
        channels=cfg.audio.channels,
    )

    print("[1/4] Audio capture", flush=True)
    capture.open()
    print(f"  opened: sample_rate={cfg.audio.sample_rate} chunk={cfg.audio.chunk_duration}s", flush=True)

    speaker = None
    if self_test:
        speaker = _start_windows_speech(
            "This is a live translator diagnostic test. The quick brown fox jumps over the lazy dog."
        )
        time.sleep(0.25)

    chunks: list[AudioChunk] = []
    frames_per_read = int(cfg.audio.sample_rate * cfg.audio.chunk_duration)
    reads = max(1, int(math.ceil(duration / cfg.audio.chunk_duration)))
    read_times: list[float] = []
    try:
        for i in range(reads):
            t0 = time.perf_counter()
            frames = capture.read_frames(frames_per_read)
            read_times.append(time.perf_counter() - t0)
            new_chunks = buffer.feed(frames)
            chunks.extend(new_chunks)
            if new_chunks:
                chunk = new_chunks[-1]
                print(
                    f"  chunk {i + 1:02d}: rms={_rms_int16(chunk.pcm):.5f} "
                    f"peak={_peak_int16(chunk.pcm):.5f} read={read_times[-1]:.3f}s",
                    flush=True,
                )
    finally:
        chunks.extend(buffer.flush())
        capture.close()
        if speaker is not None:
            speaker.wait(timeout=10)

    total_rms = _rms_int16(np.concatenate([c.pcm for c in chunks])) if chunks else 0.0
    print(f"  verdict: chunks={len(chunks)} total_rms={total_rms:.5f}", flush=True)
    if chunks and total_rms < 0.001:
        print("  WARNING: captured audio is near silence; check playback device/volume.", flush=True)
    return chunks


def run_vad(chunks: list[AudioChunk]) -> list[SpeechSegment]:
    cfg = ConfigManager().config
    print("[2/4] VAD segmentation", flush=True)
    vad = create_vad(cfg.vad.enabled, cfg.vad.threshold, cfg.audio.sample_rate)
    builder = SpeechSegmentBuilder(
        vad=vad,
        sample_rate=cfg.audio.sample_rate,
        min_speech_ms=cfg.vad.min_speech_ms,
        max_silence_ms=cfg.vad.max_silence_ms,
        padding_ms=cfg.vad.padding_ms,
        max_segment_ms=cfg.vad.max_segment_ms,
    )

    segments: list[SpeechSegment] = []
    vad_times: list[float] = []
    for i, chunk in enumerate(chunks, start=1):
        t0 = time.perf_counter()
        speech = vad.is_speech(chunk)
        seg = builder.feed(chunk)
        vad_times.append(time.perf_counter() - t0)
        print(
            f"  chunk {i:02d}: speech={speech} rms={_rms_int16(chunk.pcm):.5f} "
            f"vad={vad_times[-1]:.3f}s",
            flush=True,
        )
        if seg is not None:
            segments.append(seg)
            print(
                f"  emitted segment: samples={seg.pcm.shape[0]} rms={_rms_int16(seg.pcm):.5f}",
                flush=True,
            )
    flushed = builder.flush()
    if flushed is not None:
        segments.append(flushed)
        print(
            f"  flushed segment: samples={flushed.pcm.shape[0]} rms={_rms_int16(flushed.pcm):.5f}",
            flush=True,
        )

    avg_vad = sum(vad_times) / len(vad_times) if vad_times else 0.0
    print(f"  verdict: segments={len(segments)} avg_vad_per_chunk={avg_vad:.3f}s", flush=True)
    if chunks and not segments:
        print("  WARNING: audio was captured, but VAD did not emit a speech segment.", flush=True)
    return segments


def run_whisper(segments: list[SpeechSegment]) -> None:
    cfg = ConfigManager().config
    print("[3/4] Whisper transcription", flush=True)
    print(f"  gpu: {gpu_info()}", flush=True)
    manager = WhisperModelManager(
        model_name=cfg.stt.model,
        device=cfg.stt.device,
        compute_type=cfg.stt.compute_type,
        beam_size=cfg.stt.beam_size,
        language=cfg.stt.language,
        cpu_threads=cfg.stt.cpu_threads,
    )
    try:
        t0 = time.perf_counter()
        manager.provider
        load_time = time.perf_counter() - t0
        print(
            f"  model_loaded: {cfg.stt.model} load={load_time:.3f}s compute_type={cfg.stt.compute_type}",
            flush=True,
        )

        if not segments:
            print("  skipped: no speech segment to transcribe", flush=True)
            return
        seg = segments[0]
        audio_sec = seg.pcm.shape[0] / seg.sample_rate
        t1 = time.perf_counter()
        result = manager.transcribe(seg)
        stt_time = time.perf_counter() - t1
        rtf = stt_time / audio_sec if audio_sec else 0.0
        print(f"  segment_audio={audio_sec:.2f}s stt_time={stt_time:.3f}s rtf={rtf:.2f}x", flush=True)
        if result is None:
            print("  verdict: Whisper returned no text", flush=True)
        else:
            print(
                f"  verdict: text={result.text!r} language={result.language} confidence={result.confidence:.3f}",
                flush=True,
            )
    finally:
        manager.shutdown()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--duration", type=float, default=8.0)
    parser.add_argument("--self-test", action="store_true", help="play Windows TTS while capturing loopback")
    parser.add_argument("--skip-whisper", action="store_true")
    args = parser.parse_args()

    print("[0/4] Live Translator pipeline diagnostic", flush=True)
    print(
        f"  mode={'self-test TTS' if args.self_test else 'manual playback'} duration={args.duration}s",
        flush=True,
    )
    chunks = capture_chunks(args.duration, args.self_test)
    segments = run_vad(chunks)
    if args.skip_whisper:
        print("[3/4] Whisper transcription skipped", flush=True)
    else:
        run_whisper(segments)
    print("[4/4] Done", flush=True)


if __name__ == "__main__":
    main()
