"""Minimal faster-whisper CPU/GPU benchmark.

This intentionally bypasses the Live Translator pipeline and runs only:

    model = WhisperModel(model_path, device=..., compute_type=...)
    segments, info = model.transcribe(audio_path, beam_size=5)

Each device/compute_type pair runs in a separate subprocess so a stuck CUDA
transcribe does not block the rest of the benchmark.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import textwrap
import time
import wave
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MODEL = ROOT / "models" / "faster-whisper-small.en"
DEFAULT_AUDIO = ROOT / "tmp" / "whisper_bench.wav"


def make_test_audio(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.stat().st_size > 0:
        return
    text = (
        "This is a minimal faster whisper benchmark. "
        "We are comparing CPU and GPU transcription speed on the same audio file."
    )
    escaped_path = str(path).replace("'", "''")
    escaped_text = text.replace("'", "''")
    command = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        "$s.Volume = 100; "
        "$s.Rate = 0; "
        f"$s.SetOutputToWaveFile('{escaped_path}'); "
        f"$s.Speak('{escaped_text}'); "
        "$s.Dispose()"
    )
    subprocess.run(
        ["powershell", "-NoProfile", "-Command", command],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def wav_duration(path: Path) -> float | None:
    try:
        with wave.open(str(path), "rb") as fh:
            return fh.getnframes() / float(fh.getframerate())
    except Exception:
        return None


def run_case(model: str, audio: Path, device: str, compute_type: str, timeout: int) -> dict:
    worker = r"""
import json
import sys
import time

from faster_whisper import WhisperModel

model_path, audio_path, device, compute_type = sys.argv[1:5]
result = {
    "device": device,
    "compute_type": compute_type,
    "status": "ok",
    "load_s": None,
    "transcribe_s": None,
    "language": None,
    "language_probability": None,
    "text": "",
    "error": "",
}
try:
    t0 = time.perf_counter()
    model = WhisperModel(model_path, device=device, compute_type=compute_type)
    result["load_s"] = time.perf_counter() - t0

    t1 = time.perf_counter()
    segments, info = model.transcribe(audio_path, beam_size=5)
    parts = []
    for segment in segments:
        parts.append(segment.text.strip())
    result["transcribe_s"] = time.perf_counter() - t1
    result["language"] = getattr(info, "language", None)
    result["language_probability"] = getattr(info, "language_probability", None)
    result["text"] = " ".join(p for p in parts if p)
except Exception as exc:
    result["status"] = "error"
    result["error"] = f"{type(exc).__name__}: {exc}"
print(json.dumps(result, ensure_ascii=False), flush=True)
"""
    started = time.perf_counter()
    try:
        completed = subprocess.run(
            [sys.executable, "-u", "-c", worker, model, str(audio), device, compute_type],
            cwd=str(ROOT),
            text=True,
            capture_output=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        return {
            "device": device,
            "compute_type": compute_type,
            "status": "timeout",
            "wall_s": time.perf_counter() - started,
            "load_s": None,
            "transcribe_s": None,
            "rtf": None,
            "language": None,
            "language_probability": None,
            "text": "",
            "error": f"Timed out after {timeout}s",
            "stdout": (exc.stdout or "").strip(),
            "stderr": (exc.stderr or "").strip(),
        }

    output = completed.stdout.strip().splitlines()
    if output:
        try:
            result = json.loads(output[-1])
        except json.JSONDecodeError:
            result = {
                "device": device,
                "compute_type": compute_type,
                "status": "error",
                "error": "Worker did not emit JSON",
                "text": "",
            }
    else:
        result = {
            "device": device,
            "compute_type": compute_type,
            "status": "error",
            "error": "Worker produced no stdout",
            "text": "",
        }
    result["wall_s"] = time.perf_counter() - started
    result["stdout"] = completed.stdout.strip()
    result["stderr"] = completed.stderr.strip()
    if completed.returncode != 0 and result.get("status") == "ok":
        result["status"] = "error"
        result["error"] = f"Worker exited with {completed.returncode}"
    return result


def print_result(result: dict, audio_s: float | None) -> None:
    transcribe_s = result.get("transcribe_s")
    rtf = None
    if transcribe_s is not None and audio_s:
        rtf = transcribe_s / audio_s
    result["rtf"] = rtf

    print(
        f"{result['device']:>4} {result['compute_type']:<12} "
        f"status={result['status']:<7} "
        f"load={_fmt(result.get('load_s'))} "
        f"transcribe={_fmt(transcribe_s)} "
        f"rtf={_fmt(rtf)} "
        f"wall={_fmt(result.get('wall_s'))}"
    )
    if result.get("error"):
        print(f"  error: {result['error']}")
    if result.get("text"):
        print(f"  text: {result['text']}")


def _fmt(value: object) -> str:
    if isinstance(value, (int, float)):
        return f"{value:.2f}s"
    return "-"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=str(DEFAULT_MODEL if DEFAULT_MODEL.exists() else "small.en"))
    parser.add_argument("--audio", default=str(DEFAULT_AUDIO))
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument(
        "--cases",
        nargs="*",
        default=[
            "cpu:int8",
            "cpu:float32",
            "cuda:float16",
            "cuda:int8_float16",
            "cuda:int8",
            "cuda:int8_float32",
            "cuda:float32",
        ],
        help="Pairs like cpu:int8 cuda:int8_float32",
    )
    args = parser.parse_args()

    audio = Path(args.audio).resolve()
    make_test_audio(audio)
    audio_s = wav_duration(audio)
    print(f"model={args.model}")
    print(f"audio={audio} duration={_fmt(audio_s)}")
    print(f"timeout_per_case={args.timeout}s")
    print()

    results = []
    for case in args.cases:
        device, compute_type = case.split(":", 1)
        result = run_case(args.model, audio, device, compute_type, args.timeout)
        results.append(result)
        print_result(result, audio_s)

    out = ROOT / "logs" / "minimal_whisper_benchmark.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print()
    print(f"saved={out}")


if __name__ == "__main__":
    main()
