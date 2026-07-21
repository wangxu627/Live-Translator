# Live Translator

A **local-first** desktop application that captures Windows system audio in real time,
transcribes speech locally with GPU-accelerated Whisper, translates it into Chinese via an
OpenAI-compatible API, and shows **bilingual subtitles** in an always-on-top overlay window.

> Built following the Spec-Driven Development (SDD) workflow defined in `specs/`
> (`proposal.md` → `design.md` → `tasks.md`).

## Features

- **WASAPI loopback** capture of all Windows playback audio (no virtual audio cable needed)
- **Local STT** with `faster-whisper` (tiny → large-v3), CUDA GPU acceleration
- **Silero VAD** to skip silence and reduce inference cost
- **OpenAI-compatible translation** (OpenAI / DeepSeek / OpenRouter / OneAPI / …) to Chinese
- **Bilingual overlay** (PySide6): draggable, opacity & font adjustable, position remembered
- **SQLite history** + **SRT export**
- **Provider abstraction**: swap STT / translation engines without touching business logic

## Requirements

- Windows 11
- Python 3.12+
- NVIDIA GPU with CUDA (RTX 3060 12 GB recommended); CPU fallback works
- An OpenAI-compatible API key

## Install

This project uses [`uv`](https://github.com/astral-sh/uv) for environment and dependency management
(faster than `pip`/`venv`, with a lockfile).

```bash
# 1. Create a virtualenv managed by uv (uses your pinned Python or system Python)
uv venv

# 2. Create the lockfile (uv.lock) and install runtime + dev dependencies
uv sync
```

`uv sync` installs the project in editable mode plus the `dev` group (pytest).
To run anything inside this environment without activating it, prefix with `uv run`.

> On a fresh machine without a suitable Python, uv can fetch one for you:
> `uv python install 3.12` (matches `requires-python`). A `.python-version` file is
> optional and can pin this per-project.

## Configure

Edit `config/config.yaml`:

- `translation.api_key` — your API key (required)
- `stt.model` — Whisper model size
- Optionally `translation.api_base` / `translation.model` for DeepSeek, OpenRouter, etc.

## Run

```bash
uv run python main.py
```

Or activate the environment first:

```bash
.venv\Scripts\activate      # Windows
python main.py
```

Click **Start**, play English audio (video / meeting / livestream), and read the bilingual
subtitles. Use the control window to stop or export SRT.

## Architecture

Every stage is an independent worker communicating through queues (no shared mutable state):

```
Windows Audio (WASAPI loopback)
        -> Audio Capture -> VAD -> STT (faster-whisper)
        -> Sentence Builder -> Translation -> Overlay + SQLite History
```

See `specs/design.md` for the full design, ADRs, and data-flow diagrams.

## Project layout

```
app/
  audio/      WASAPI capture, chunk buffer, device enumeration
  vad/        Silero VAD, speech segment builder
  stt/        STT provider interface + faster-whisper provider + model manager
  subtitle/   immutable model, sentence builder, rolling window, dedup
  translation/ provider interface, OpenAI provider, Ollama skeleton, retry
  overlay/    PySide6 overlay window, renderer, Qt bridge
  storage/    SQLite manager (history + configuration)
  config/     ConfigManager (YAML)
  ui/         settings + control windows
  exporter/   SRT exporter
  models/     immutable data models
  utils/      logging
  engine/     asyncio pipeline orchestration
```

## Testing

```bash
uv sync            # ensures the `dev` group (pytest) is installed
uv run pytest
```

(If you activated the environment, a plain `pytest` works too.)
