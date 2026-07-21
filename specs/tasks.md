# Tasks: Local Live Translator

- Spec ID: 001
- Status: Draft
- Depends On:
  - proposal.md
  - design.md

---

# Task Status

| Status | Meaning |
|----------|----------|
| TODO | Not started |
| IN_PROGRESS | Currently implementing |
| DONE | Completed |
| BLOCKED | Waiting for dependency |

---

# Milestone 1 — Project Foundation

## T001 Initialize Project

Priority: P0

Description

Create project structure.

Deliverables

- Python project
- virtual environment
- pyproject.toml
- README
- package layout

Acceptance

Project can run successfully.

---

## T002 Configure Development Environment

Priority: P0

Install

- faster-whisper
- PySide6
- loguru
- pydantic
- pyyaml
- sqlalchemy (optional)

Acceptance

All dependencies installed.

---

## T003 Configuration Module

Priority: P0

Implement

ConfigManager

Features

- load yaml
- save yaml
- defaults

Acceptance

Configuration persists.

---

## T004 Logging Module

Priority: P0

Implement

- application logger
- rotating logs
- debug mode

Acceptance

Logs generated correctly.

---

# Milestone 2 — Audio Pipeline

## T005 WASAPI Capture

Priority: P0

Implement

System audio capture.

Acceptance

Can continuously capture Windows playback audio.

---

## T006 Audio Buffer

Priority: P0

Implement

Audio chunk buffer.

Chunk size

1 second.

Acceptance

Continuous chunks generated.

---

## T007 Audio Queue

Priority: P0

Implement

async queue

Acceptance

Producer/consumer works.

---

## T008 Audio Device Detection

Priority: P1

Enumerate playback devices.

Acceptance

Devices listed.

---

# Milestone 3 — Voice Activity Detection

## T009 Integrate Silero VAD

Priority: P0

Acceptance

Silence filtered.

---

## T010 Speech Segment Builder

Priority: P0

Merge adjacent speech.

Acceptance

Speech segments generated.

---

# Milestone 4 — Speech Recognition

## T011 STT Provider Interface

Priority: P0

Create abstract provider.

Acceptance

Interface completed.

---

## T012 Faster Whisper Provider

Priority: P0

Implement provider.

Acceptance

Can recognize speech.

---

## T013 Whisper Model Manager

Priority: P0

Support

tiny

base

small

medium

large-v3

Acceptance

Model switchable.

---

## T014 GPU Detection

Priority: P1

Detect CUDA availability.

Acceptance

Automatic device selection.

---

## T015 Incremental Recognition

Priority: P1

Improve streaming experience.

Acceptance

Partial results generated.

---

# Milestone 5 — Subtitle Builder

## T016 Subtitle Model

Priority: P0

Create immutable model.

Acceptance

Model completed.

---

## T017 Sentence Builder

Priority: P0

Merge Whisper fragments.

Acceptance

Complete sentences produced.

---

## T018 Subtitle Queue

Priority: P0

Acceptance

Subtitle pipeline works.

---

## T019 Rolling Subtitle Window

Priority: P0

Maximum

5~10 items.

Acceptance

Old subtitles removed automatically.

---

## T020 Duplicate Detection

Priority: P1

Acceptance

Repeated Whisper outputs merged.

---

# Milestone 6 — Translation

## T021 Translation Provider Interface

Priority: P0

Acceptance

Abstract interface completed.

---

## T022 OpenAI Provider

Priority: P0

Support

OpenAI-compatible API.

Acceptance

Translation succeeds.

---

## T023 Retry Strategy

Priority: P1

Retry

Timeout

Backoff

Acceptance

Network failures handled.

---

## T024 Translation Queue

Priority: P0

Acceptance

Async translation.

---

## T025 Ollama Provider Skeleton

Priority: P2

Placeholder implementation.

Acceptance

Architecture prepared.

---

# Milestone 7 — Overlay

## T026 Overlay Window

Priority: P0

Acceptance

Window displayed.

---

## T027 Subtitle Renderer

Priority: P0

Render bilingual subtitles.

Acceptance

Subtitles visible.

---

## T028 Scrolling Subtitle View

Priority: P0

Acceptance

History scrolls.

---

## T029 Window Dragging

Priority: P1

Acceptance

Movable.

---

## T030 Remember Window Position

Priority: P1

Acceptance

Position restored.

---

## T031 Opacity Control

Priority: P1

Acceptance

Opacity configurable.

---

## T032 Font Settings

Priority: P1

Acceptance

Font configurable.

---

# Milestone 8 — Database

## T033 SQLite Manager

Priority: P0

Acceptance

Database initialized.

---

## T034 History Table

Priority: P0

Acceptance

Schema created.

---

## T035 Save Subtitle History

Priority: P0

Acceptance

History persisted.

---

## T036 Load History

Priority: P1

Acceptance

History view works.

---

# Milestone 9 — Export

## T037 Export Interface

Priority: P0

Acceptance

Exporter abstraction completed.

---

## T038 SRT Exporter

Priority: P0

Acceptance

Exports valid SRT.

---

## T039 Export UI

Priority: P1

Acceptance

Export button works.

---

# Milestone 10 — Settings

## T040 Settings Window

Priority: P1

Acceptance

UI completed.

---

## T041 Whisper Settings

Priority: P1

Acceptance

Model configurable.

---

## T042 Translation Settings

Priority: P1

Acceptance

Provider configurable.

---

## T043 API Key Management

Priority: P1

Acceptance

Keys saved securely.

---

# Milestone 11 — Stability

## T044 Error Handling

Priority: P0

Acceptance

Recover from failures.

---

## T045 Graceful Shutdown

Priority: P0

Acceptance

Resources released.

---

## T046 Memory Cleanup

Priority: P1

Acceptance

Long-running stable.

---

## T047 Queue Monitoring

Priority: P1

Acceptance

Queue sizes logged.

---

# Milestone 12 — Performance

## T048 Recognition Benchmark

Priority: P1

Acceptance

Latency measured.

---

## T049 Translation Benchmark

Priority: P1

Acceptance

Latency measured.

---

## T050 End-to-End Benchmark

Priority: P1

Target

1~2 seconds.

Acceptance

Performance target achieved.

---

# Milestone 13 — Testing

## T051 Unit Tests

Priority: P1

Coverage

Core modules.

---

## T052 Integration Tests

Priority: P1

Pipeline tests.

---

## T053 Long Running Test

Priority: P1

Run

2 hours.

Acceptance

Stable.

---

## T054 GPU Test

Priority: P1

Acceptance

CUDA works.

---

# Milestone 14 — Documentation

## T055 Installation Guide

Priority: P1

Acceptance

New users can install.

---

## T056 Configuration Guide

Priority: P1

Acceptance

All configuration documented.

---

## T057 Architecture Documentation

Priority: P2

Acceptance

Architecture diagrams added.

---

## T058 Troubleshooting

Priority: P2

Acceptance

Common issues documented.

---

# Milestone 15 — Release

## T059 Build Executable

Priority: P1

Use

PyInstaller.

Acceptance

Standalone executable generated.

---

## T060 Packaging

Priority: P1

Acceptance

Release package created.

---

## T061 GitHub Release

Priority: P2

Acceptance

Release published.

---

## T062 Open Source Preparation

Priority: P2

Add

LICENSE

CONTRIBUTING

CODE_OF_CONDUCT

Acceptance

Repository ready.

---

# Dependency Graph

Foundation

↓

Audio

↓

VAD

↓

STT

↓

Subtitle Builder

↓

Translation

↓

Overlay

↓

Database

↓

Export

↓

Settings

↓

Testing

↓

Release

---

# MVP Definition

The MVP is complete when the following tasks are finished:

- T001–T038

This delivers:

✓ Windows audio capture

✓ Local Whisper transcription

✓ OpenAI translation

✓ Bilingual overlay

✓ Subtitle history

✓ SRT export

---

# Stretch Goals

After MVP:

- Ollama Translation
- Multi-language
- OBS Plugin
- OCR
- Meeting Assistant
- AI Summary
- Plugin System