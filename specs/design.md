# Design: Local Live Translator

- Spec ID: 001
- Status: Draft
- Depends On: proposal.md

---

# 1. Architecture Overview

## Design Principles

The application follows a local-first, streaming-first architecture.

Core principles:

- Local speech recognition
- Streaming processing
- Provider abstraction
- Asynchronous pipeline
- Modular architecture
- Extensible components
- Loose coupling

The application should avoid embedding vendor-specific logic into business modules.

---

# 2. High-Level Architecture

                    +----------------------+
                    |   Windows Audio      |
                    |  WASAPI Loopback     |
                    +----------+-----------+
                               |
                               v
                    +----------------------+
                    | Audio Capture        |
                    +----------+-----------+
                               |
                               v
                    +----------------------+
                    | Voice Activity       |
                    | Detection (VAD)      |
                    +----------+-----------+
                               |
                               v
                    +----------------------+
                    | STT Provider         |
                    | faster-whisper       |
                    +----------+-----------+
                               |
                               v
                    +----------------------+
                    | Sentence Builder     |
                    +----------+-----------+
                               |
                  +------------+------------+
                  |                         |
                  v                         v
         +------------------+      +------------------+
         | Subtitle History |      | Translation      |
         | SQLite           |      | Provider         |
         +--------+---------+      +--------+---------+
                  |                         |
                  +------------+------------+
                               |
                               v
                    +----------------------+
                    | Overlay Window       |
                    +----------------------+

---

# 3. Runtime Pipeline

The application operates as a continuous asynchronous pipeline.

Audio

↓

Chunk Buffer

↓

Voice Activity Detection

↓

Speech Recognition

↓

Sentence Aggregation

↓

Translation

↓

Overlay

↓

Persistence

Every stage should be independent and communicate through asynchronous queues.

No stage should directly invoke another stage.

---

# 4. Module Structure

app/

├── audio/

├── vad/

├── stt/

├── translation/

├── subtitle/

├── overlay/

├── storage/

├── config/

├── ui/

├── exporter/

├── models/

├── providers/

└── utils/

Each module owns its own responsibility.

---

# 5. Module Responsibilities

## audio

Responsibilities

- WASAPI Loopback
- Audio buffering
- Sample rate conversion
- Audio chunk generation

Output

AudioChunk

---

## vad

Responsibilities

- Detect speech
- Ignore silence
- Reduce unnecessary Whisper inference

Recommended

Silero VAD

---

## stt

Responsibilities

- Speech recognition
- Timestamp generation
- Incremental recognition

Implementation

faster-whisper

---

## subtitle

Responsibilities

- Sentence completion
- Subtitle buffering
- Subtitle scrolling
- Duplicate removal

---

## translation

Responsibilities

- Translation requests
- Provider routing
- Retry
- Timeout

---

## overlay

Responsibilities

- Render subtitles
- Window movement
- Opacity
- Font
- Scroll

---

## storage

Responsibilities

SQLite

Store

Subtitle

Configuration

History

---

## exporter

Responsibilities

Export

SRT

Future

VTT

ASS

TXT

---

# 6. Data Flow

AudioChunk

↓

SpeechSegment

↓

RecognitionResult

↓

Subtitle

↓

TranslationResult

↓

OverlayItem

↓

HistoryRecord

Every stage produces immutable objects.

Objects should never be modified after creation.

---

# 7. Data Models

## AudioChunk

Fields

- id
- timestamp
- pcm
- sample_rate
- duration

---

## RecognitionResult

Fields

- id
- text
- language
- confidence
- begin_time
- end_time

---

## Subtitle

Fields

- id
- original
- translated
- created_at
- latency

---

## HistoryRecord

Fields

- id
- timestamp
- original
- translated
- recognition_latency
- translation_latency

---

# 8. Provider Architecture

The project uses Provider Pattern.

               Provider

                  ▲

      ┌───────────┴───────────┐

      │                       │

 STTProvider         TranslationProvider

      ▲                       ▲

      │                       │

 faster-whisper      OpenAI Provider

                             ▲

                             │

                       Ollama Provider

Business modules never depend on concrete implementations.

---

# 9. STT Provider Interface

Every STT implementation should expose

initialize()

transcribe(audio_chunk)

shutdown()

Future implementations

whisper.cpp

MLX Whisper

Sherpa

Azure Speech

---

# 10. Translation Provider Interface

Every provider exposes

initialize()

translate(text)

shutdown()

Supported

OpenAI

Future

Ollama

DeepSeek

Gemini

OneAPI

---

# 11. Queue Architecture

The system communicates entirely through queues.

Audio Queue

↓

VAD Queue

↓

STT Queue

↓

Translation Queue

↓

Overlay Queue

↓

History Queue

Advantages

No blocking

Easy debugging

Easy replacement

Easy scaling

---

# 12. Concurrency Model

Main Thread

UI

Background Tasks

Audio Capture

STT

Translation

Database

Exporter

Communication

asyncio.Queue

No shared mutable state.

---

# 13. Configuration System

Configuration stored as YAML.

config.yaml

Sections

audio

stt

translation

overlay

history

logging

Example

audio:

sample_rate: 16000

chunk_duration: 1.0

stt:

provider: faster-whisper

model: large-v3

beam_size: 5

translation:

provider: openai

model: gpt-4.1-mini

overlay:

font_size: 26

opacity: 90

---

# 14. Database Design

SQLite

Tables

subtitle_history

configuration

subtitle_history

id

created_at

original

translated

recognition_latency

translation_latency

configuration

key

value

---

# 15. Overlay Design

Overlay should support

Resizable

Movable

Always On Top

Opacity

Font Size

Line Count

Automatic scrolling

Dual language

Overlay should not steal keyboard focus.

---

# 16. Subtitle Strategy

Do not overwrite previous subtitle.

Maintain rolling window.

Example

Hello everyone.

Welcome to today's meeting.

Today we discuss AI.

Maximum

5~10 visible subtitles.

---

# 17. Sentence Builder

Whisper often returns fragments.

The sentence builder merges

partial sentence

↓

completed sentence

↓

translation

This significantly improves translation quality.

---

# 18. Error Handling

Translation timeout

↓

Display original subtitle

Whisper failure

↓

Retry

SQLite locked

↓

Retry

Network disconnected

↓

Pause translation

Continue recognition

The application should never terminate because one provider fails.

---

# 19. Logging

Use loguru.

Levels

INFO

WARNING

ERROR

DEBUG

Separate log files

application.log

stt.log

translation.log

---

# 20. Performance Targets

Speech Recognition

<800 ms

Translation

<800 ms

Overlay refresh

<50 ms

Memory

<2 GB

GPU

RTX3060

End-to-end

1~2 seconds

---

# 21. Directory Layout

project/

├── app/

├── docs/

├── specs/

├── config/

├── exports/

├── data/

├── logs/

├── tests/

└── main.py

---

# 22. Future Extension Points

The architecture should support future providers without modifying business logic.

Potential extensions

Microphone input

OBS Plugin

OCR

Meeting transcription

Multi-language

AI summary

Terminology replacement

Plugin system

REST API

WebSocket API

---

# 23. Architecture Decisions (ADR)

ADR-001

Python selected because Whisper ecosystem is the most mature.

ADR-002

Use faster-whisper instead of official Whisper for GPU performance.

ADR-003

Use SQLite instead of external database for zero-dependency deployment.

ADR-004

Translation is abstracted behind a Provider interface.

ADR-005

Streaming pipeline is preferred over request-response architecture.

ADR-006

Business modules must never directly depend on UI.

ADR-007

Every module communicates through immutable objects.

ADR-008

Queue-based asynchronous processing is preferred over synchronous invocation.

---

# 24. Open Questions

Future versions may evaluate

Offline translation models

Streaming translation

WebRTC audio

Cross-platform support

GPU scheduling optimization

These topics are intentionally deferred.

---

# 25. Acceptance Criteria

The design is considered complete when

- Every responsibility belongs to exactly one module.

- Providers can be replaced without modifying business logic.

- Every module communicates through queues.

- Overlay remains independent from STT implementation.

- Translation remains independent from Whisper.

- Future Ollama support requires only implementing a new Translation Provider.

- The application satisfies all requirements defined in proposal.md.