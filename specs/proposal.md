# Proposal: Local Live Translator

- **Spec ID:** 001
- **Status:** Proposed
- **Author:** ChatGPT
- **Created:** 2026-07-20
- **Target Platform:** Windows 11
- **Language:** Python 3.12+

---

# 1. Overview

## Summary

Develop a local-first desktop application that captures system audio in real time, converts speech to text using a local Speech-to-Text (STT) engine accelerated by GPU, translates recognized text into Chinese using an OpenAI-compatible API, and displays bilingual subtitles in an always-visible overlay window.

The application is designed for watching English videos, online meetings, livestreams, and browser-based media while providing low-latency bilingual subtitles.

Although the first version focuses on Windows desktop usage, the architecture should be extensible enough to support additional translation providers, local LLMs, subtitle exporters, and future audio sources without significant refactoring.

---

# 2. Problem Statement

Existing subtitle solutions generally suffer from one or more of the following limitations:

- Depend entirely on cloud speech recognition
- High latency
- Poor subtitle quality
- Limited translation providers
- Difficult to extend
- Closed source
- Unable to capture arbitrary system audio
- No local GPU acceleration
- No reusable architecture

For users who frequently consume English content (YouTube, online meetings, livestreams, courses, movies), there is currently no lightweight, local-first solution that combines:

- Local speech recognition
- Flexible translation
- Real-time subtitle overlay
- Open architecture

---

# 3. Goals

The project aims to build a modern local subtitle translation platform with the following objectives.

## Primary Goals

- Capture all Windows system playback audio
- Perform speech recognition locally using GPU acceleration
- Display recognized English subtitles in real time
- Translate English subtitles into Chinese
- Display bilingual subtitles
- Maintain end-to-end latency within 1–2 seconds
- Support long-running continuous recognition
- Provide a clean desktop overlay
- Export subtitle history

---

## Secondary Goals

- Modular architecture
- Provider abstraction
- Easy addition of new translation providers
- Easy addition of new STT engines
- Configurable Whisper models
- Configuration persistence
- Subtitle history database

---

# 4. Success Criteria

The project will be considered successful when all of the following are achieved.

## Functional

✓ Capture browser audio

✓ Capture media player audio

✓ Local speech recognition

✓ Chinese translation

✓ Bilingual overlay

✓ Continuous subtitle scrolling

✓ Subtitle history

✓ Export subtitles

---

## Performance

Speech recognition latency:

Target:

< 1 second

Translation latency:

< 1 second

Overall latency:

1–2 seconds

Memory usage should remain stable during continuous operation.

---

## User Experience

The application should require minimal configuration.

Typical workflow:

Launch application

↓

Click Start

↓

Watch video

↓

Read subtitles

No manual audio routing or virtual audio devices should be required.

---

# 5. Scope

## In Scope

### Audio

- Windows WASAPI Loopback
- Entire system audio
- Continuous streaming capture
- Voice Activity Detection (VAD)

---

### Speech Recognition

- Local execution
- GPU acceleration
- faster-whisper
- Multiple Whisper models

Supported models include:

- tiny
- base
- small
- medium
- large-v3

Model switching should be configurable.

---

### Translation

First version:

OpenAI-compatible APIs

Examples:

- OpenAI
- DeepSeek
- OpenRouter
- OneAPI

Future versions:

- Ollama

---

### Overlay

Display:

Original English

Translated Chinese

Support:

- Window dragging
- Adjustable opacity
- Adjustable font size
- Remember window position
- Continuous subtitle scrolling

---

### Subtitle Management

Maintain subtitle history.

Support export.

Supported export format:

- SRT

---

### Configuration

Persistent configuration.

Including:

- Whisper model
- API endpoint
- API key
- Overlay settings
- Translation settings

---

### Database

SQLite

Store:

- Timestamp
- Original text
- Translation
- Recognition latency
- Translation latency

---

# 6. Out of Scope

The following features are intentionally excluded from the first release.

## Audio

- Microphone recognition
- Multi-device mixing
- Remote audio streams

---

## Translation

- Offline translation models
- Multi-step translation pipeline

---

## Speech

- Text-to-Speech
- Voice cloning
- AI dubbing

---

## Video

- OCR subtitles
- Video rendering
- Burned-in subtitles

---

## Collaboration

- Cloud synchronization
- Multi-user accounts
- Remote service deployment

---

# 7. Functional Requirements

## FR-001

The application shall capture all Windows playback audio.

Priority:

MUST

---

## FR-002

The application shall continuously process incoming audio.

Priority:

MUST

---

## FR-003

The application shall perform speech recognition locally.

Priority:

MUST

---

## FR-004

The application shall support GPU acceleration.

Priority:

MUST

---

## FR-005

The application shall support multiple Whisper models.

Priority:

MUST

---

## FR-006

The application shall translate recognized English into Chinese.

Priority:

MUST

---

## FR-007

The application shall display bilingual subtitles.

Priority:

MUST

---

## FR-008

The application shall maintain a scrolling subtitle history.

Priority:

MUST

---

## FR-009

The application shall persist subtitle history.

Priority:

MUST

---

## FR-010

The application shall export subtitles as SRT.

Priority:

SHOULD

---

## FR-011

The application shall remember user configuration.

Priority:

SHOULD

---

## FR-012

The application shall expose provider interfaces for STT and Translation.

Priority:

SHOULD

---

## FR-013

The application shall support future Ollama integration without architectural changes.

Priority:

SHOULD

---

# 8. Non-functional Requirements

## Performance

- End-to-end latency ≤ 2 seconds
- Continuous recognition
- Stable memory usage

---

## Reliability

Application should continue running even if:

- Translation API temporarily fails
- Network disconnects
- Silent audio periods occur

---

## Extensibility

New providers should be added by implementing interfaces rather than modifying business logic.

---

## Maintainability

Business logic should be independent from:

- UI
- Translation provider
- Whisper implementation

---

## Usability

The application should be usable by non-technical users.

Most users should only configure:

- API Key
- Whisper Model

---

# 9. Constraints

## Platform

Windows 11

---

## Language

Python

---

## GPU

NVIDIA RTX 3060 12GB

CUDA acceleration available.

---

## STT

faster-whisper

---

## Translation

OpenAI-compatible APIs

---

## Database

SQLite

---

## UI

PySide6

---

# 10. Risks

| Risk | Impact | Mitigation |
|-------|---------|------------|
| Whisper latency | Medium | Configurable model selection |
| Translation API latency | Medium | Async pipeline |
| Network instability | Medium | Retry and timeout strategy |
| Long subtitle accumulation | Low | Sliding subtitle buffer |
| Large memory usage | Low | Incremental cleanup |

---

# 11. Milestones

## Milestone 1

Infrastructure

- Audio capture
- Whisper
- Overlay

Expected outcome:

Real-time English subtitles.

---

## Milestone 2

Translation

- OpenAI Provider
- Chinese subtitles

Expected outcome:

Bilingual subtitles.

---

## Milestone 3

Persistence

- SQLite
- Configuration
- History
- Export

---

## Milestone 4

Polish

- UI improvements
- Settings page
- Hotkeys
- Performance optimization

---

# 12. Future Roadmap

The architecture should support future expansion.

Potential future capabilities include:

- Ollama translation
- Offline translation models
- Microphone transcription
- Teams meeting subtitles
- Zoom meeting subtitles
- OBS integration
- OCR subtitle recognition
- Multi-language translation
- AI terminology replacement
- Automatic meeting summary
- Subtitle search
- ASS/VTT export
- Plugin system

These features are not part of the current proposal but should influence architectural decisions.

---

# 13. Acceptance Criteria

The proposal is accepted when the application can:

- Capture Windows system audio
- Perform local speech recognition
- Translate English into Chinese
- Display bilingual subtitles
- Maintain subtitle history
- Export SRT subtitles
- Run continuously with stable performance
- Achieve approximately 1–2 second end-to-end latency
- Provide an architecture suitable for future provider extensions
