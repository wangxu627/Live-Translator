"""Pipeline orchestration (engine, design §3 / §11).

Every stage is an independent asyncio coroutine that communicates only through queues
(ADR-008). Blocking work (audio record, Whisper, translation, DB) runs in the default
thread pool via ``run_in_executor`` so the event loop stays responsive.

Layout:

    audio_producer -> [audio_q]
    vad_stage      -> [seg_q]
    stt_stage      -> [sub_q]      (sentence builder merges Whisper fragments)
    translation_stage -> OverlayBridge + [history_q]
    history_stage  -> SQLite

A sentinel object drains the pipeline gracefully on shutdown (T045).
"""

from __future__ import annotations

import asyncio
import threading
import time
from typing import Any, Callable, Dict, List, Optional

from app.audio.buffer import AudioBuffer
from app.audio.capture import WasapiLoopbackCapture
from app.config.manager import AppConfig
from app.models.data import (
    AudioChunk,
    HistoryRecord,
    OverlayItem,
    RecognitionResult,
    SpeechSegment,
    Subtitle,
)
from app.stt.manager import WhisperModelManager
from app.subtitle.builder import SentenceBuilder
from app.subtitle.dedup import is_duplicate
from app.translation import create_translation_provider
from app.utils.audio_dump import save_segment_wav
from app.utils.logging import get_logger
from app.vad.segment import SpeechSegmentBuilder
from app.vad.silero import create_vad

logger = get_logger("engine")

_SENTINEL = object()


class Pipeline:
    def __init__(
        self,
        config: AppConfig,
        bridge: Any,  # OverlayBridge (QObject with .push); not imported here to stay GUI-free
        storage: Any,  # SQLiteManager
        on_log: Optional[Callable[[str], None]] = None,
        on_status: Optional[Callable[[str], None]] = None,
    ):
        self.config = config
        self.bridge = bridge
        self.storage = storage
        self._on_log = on_log or (lambda s: None)
        self._on_status = on_status or (lambda s: None)

        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._tasks: List[asyncio.Task] = []

        # Heavy resources (capture device, VAD model, Whisper model, translator)
        # are created lazily in _run() on Start, so opening the app is instant and
        # we never load torch/Whisper/audio before the user actually starts a session.
        self._capture = None
        self._buffer = None
        self._vad = None
        self._seg_builder = None
        self._stt = None
        self._sentence_builder = None
        self._translation = None
        self._recent_originals: List[str] = []
        # VAD dump 计数器:每次 _vad_stage 启动时归零
        self._seg_dump_counter = 0

        # queues
        self._audio_q: asyncio.Queue = asyncio.Queue()
        self._seg_q: asyncio.Queue = asyncio.Queue()
        self._sub_q: asyncio.Queue = asyncio.Queue()
        self._history_q: asyncio.Queue = asyncio.Queue()

    # ---- public control --------------------------------------------------- #
    def start(self) -> None:
        if self._running:
            return
        self._running = True
        try:
            self.bridge.push(OverlayItem(original="Listening for speech...", translated=""))
        except Exception as exc:  # noqa: BLE001
            logger.error(f"Overlay placeholder push error: {exc}")
        self._thread = threading.Thread(target=self._thread_main, name="pipeline", daemon=True)
        self._thread.start()
        self._on_status("Running")
        self._on_log("Pipeline started")

    def stop(self) -> None:
        if not self._running:
            return
        self._running = False
        self._on_status("Stopping...")
        # wait for the background thread to finish draining
        if self._thread is not None:
            self._thread.join(timeout=15)
        try:
            self.bridge.clear()
        except Exception as exc:  # noqa: BLE001
            logger.error(f"Overlay clear error: {exc}")
        self._on_status("Idle")
        self._on_log("Pipeline stopped")

    def apply_config(self, changes: Dict[str, Any]) -> None:
        """Hot-apply a subset of configuration changes from the settings dialog."""
        a = self.config.audio
        vad = self.config.vad
        stt = self.config.stt
        tr = self.config.translation
        ov = self.config.overlay
        if "audio.chunk_duration" in changes:
            a.chunk_duration = float(changes["audio.chunk_duration"])
            # Rebuild chunking state so new duration applies immediately.
            if self._buffer is not None:
                self._buffer = AudioBuffer(
                    sample_rate=a.sample_rate,
                    chunk_duration=a.chunk_duration,
                    channels=a.channels,
                )
        if "vad.max_silence_ms" in changes:
            vad.max_silence_ms = int(changes["vad.max_silence_ms"])
            if self._seg_builder is not None:
                self._seg_builder.max_silence_ms = vad.max_silence_ms
        if "vad.enforce_max_segment" in changes:
            vad.enforce_max_segment = bool(changes["vad.enforce_max_segment"])
            if self._seg_builder is not None:
                self._seg_builder.enforce_max_segment = vad.enforce_max_segment
        if "vad.max_segment_ms" in changes:
            vad.max_segment_ms = int(changes["vad.max_segment_ms"])
            if self._seg_builder is not None:
                self._seg_builder.max_segment_ms = vad.max_segment_ms
        if "stt.model" in changes and changes["stt.model"] != stt.model:
            stt.model = changes["stt.model"]
            # apply now only if the model manager already exists (session started)
            if self._stt is not None and self._stt.model_name != changes["stt.model"]:
                self._stt.set_model(changes["stt.model"])
        if "translation.provider" in changes:
            tr.provider = changes["translation.provider"]
        if "translation.api_key" in changes:
            tr.api_key = changes["translation.api_key"]
        if "translation.api_base" in changes:
            tr.api_base = changes["translation.api_base"]
        if "translation.model" in changes:
            tr.model = changes["translation.model"]
        if "translation.target_language" in changes:
            tr.target_language = changes["translation.target_language"]
        # rebuild translator if relevant fields changed (only if a session is running)
        if any(k.startswith("translation.") for k in changes) and self._translation is not None:
            self._translation = create_translation_provider(
                tr.provider,
                api_base=tr.api_base,
                api_key=tr.api_key,
                model=tr.model,
                target_language=tr.target_language,
                timeout=tr.timeout,
                max_retries=tr.max_retries,
                retry_backoff=tr.retry_backoff,
            )
            self._translation.initialize()
        if "overlay.font_size" in changes:
            ov.font_size = changes["overlay.font_size"]
        if "overlay.opacity" in changes:
            ov.opacity = changes["overlay.opacity"]
        self._on_log("Settings applied")

    # ---- resource construction (lazy, on Start) --------------------------- #
    def _build_resources(self) -> None:
        """Create heavy resources. Called from _run() so the app opens instantly."""
        a = self.config.audio
        self._capture = WasapiLoopbackCapture(
            sample_rate=a.sample_rate, channels=a.channels, device_index=a.device_index
        )
        self._buffer = AudioBuffer(
            sample_rate=a.sample_rate, chunk_duration=a.chunk_duration, channels=a.channels
        )
        self._vad = create_vad(
            enabled=self.config.vad.enabled,
            threshold=self.config.vad.threshold,
            sample_rate=a.sample_rate,
        )
        self._seg_builder = SpeechSegmentBuilder(
            vad=self._vad,
            sample_rate=a.sample_rate,
            min_speech_ms=self.config.vad.min_speech_ms,
            max_silence_ms=self.config.vad.max_silence_ms,
            padding_ms=self.config.vad.padding_ms,
            enforce_max_segment=self.config.vad.enforce_max_segment,
            max_segment_ms=self.config.vad.max_segment_ms,
        )
        s = self.config.stt
        self._stt = WhisperModelManager(
            model_name=s.model,
            device=s.device,
            compute_type=s.compute_type,
            beam_size=s.beam_size,
            language=s.language,
            cpu_threads=s.cpu_threads,
            download_root=s.download_root,
            models_dir=s.models_dir,
        )
        self._sentence_builder = SentenceBuilder()
        t = self.config.translation
        if t.enabled:
            self._translation = create_translation_provider(
                t.provider,
                api_base=t.api_base,
                api_key=t.api_key,
                model=t.model,
                target_language=t.target_language,
                timeout=t.timeout,
                max_retries=t.max_retries,
                retry_backoff=t.retry_backoff,
            )
        else:
            self._translation = None
            logger.info("Translation disabled; showing recognized (original) text only")

    # ---- thread entry ------------------------------------------------------ #
    def _thread_main(self) -> None:
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self._run())
        except Exception as exc:  # noqa: BLE001
            logger.error(f"Pipeline crashed: {exc}")
            self._on_log(f"Pipeline error: {exc}")
        finally:
            self._loop.close()

    # ---- orchestration ----------------------------------------------------- #
    async def _run(self) -> None:
        loop = self._loop
        # build heavy resources first
        try:
            self._build_resources()
        except Exception as exc:  # noqa: BLE001
            logger.error(f"Failed to build pipeline resources: {exc}")
            self._on_log(f"Init error: {exc}")
            return
        # initialize providers (loads models / opens network clients)
        try:
            self._stt.provider  # triggers lazy load
            if self._translation is not None:
                self._translation.initialize()
        except Exception as exc:  # noqa: BLE001
            logger.error(f"Provider initialization failed: {exc}")
            self._on_log(f"Init error: {exc}")

        self._tasks = [
            loop.create_task(self._audio_producer(), name="audio"),
            loop.create_task(self._vad_stage(), name="vad"),
            loop.create_task(self._stt_stage(), name="stt"),
            loop.create_task(self._translation_stage(), name="translation"),
            loop.create_task(self._history_stage(), name="history"),
            loop.create_task(self._monitor(), name="monitor"),
        ]
        try:
            await asyncio.gather(*self._tasks)
        finally:
            self._stt.shutdown()
            if self._translation is not None:
                self._translation.shutdown()
            self._capture.close()

    # ---- stages ------------------------------------------------------------ #
    async def _audio_producer(self) -> None:
        a = self.config.audio
        frames_per_read = int(a.sample_rate * a.chunk_duration)
        try:
            await self._loop.run_in_executor(None, self._capture.open)
        except Exception as exc:  # noqa: BLE001
            logger.error(f"Could not open audio capture: {exc}")
            self._on_log(f"Audio error: {exc}")
            await self._audio_q.put(_SENTINEL)
            return
        try:
            while self._running:
                frames = await self._loop.run_in_executor(None, self._capture.read_frames, frames_per_read)
                chunks = self._buffer.feed(frames)
                for c in chunks:
                    await self._audio_q.put(c)
        except Exception as exc:  # noqa: BLE001
            logger.error(f"Audio producer error: {exc}")
        finally:
            for c in self._buffer.flush():
                await self._audio_q.put(c)
            await self._audio_q.put(_SENTINEL)
            logger.info("audio_producer done")

    async def _vad_stage(self) -> None:
        # 调试开关:开启后,每段切出来的语音段写到 wav,便于人工听检切片效果
        dump_enabled = self.config.vad.dump_segments
        dump_dir = self.config.vad.dump_dir

        def _maybe_dump(seg: SpeechSegment) -> None:
            if not dump_enabled:
                return
            self._seg_dump_counter += 1
            path = save_segment_wav(seg, dump_dir, self._seg_dump_counter)
            if path is not None:
                logger.info(f"Dumped segment #{self._seg_dump_counter} -> {path}")

        try:
            while True:
                chunk = await self._audio_q.get()
                if chunk is _SENTINEL:
                    seg = self._seg_builder.flush()
                    if seg is not None:
                        _maybe_dump(seg)
                        await self._seg_q.put(seg)
                    break
                if not isinstance(chunk, AudioChunk):
                    continue
                try:
                    seg = self._seg_builder.feed(chunk)
                except Exception as exc:  # noqa: BLE001
                    logger.error(f"VAD error: {exc}")
                    continue
                if seg is not None:
                    _maybe_dump(seg)
                    await self._seg_q.put(seg)
        finally:
            await self._seg_q.put(_SENTINEL)
            logger.info("vad_stage done")

    async def _stt_stage(self) -> None:
        try:
            while True:
                try:
                    seg = await asyncio.wait_for(self._seg_q.get(), timeout=1.0)
                except asyncio.TimeoutError:
                    # idle: flush any buffered sentence so it still gets translated
                    try:
                        sub = self._sentence_builder.maybe_idle_emit()
                    except Exception:  # noqa: BLE001
                        sub = None
                    if sub is not None:
                        await self._sub_q.put(sub)
                    continue
                if seg is _SENTINEL:
                    sub = self._sentence_builder.flush()
                    if sub is not None:
                        await self._sub_q.put(sub)
                    break
                if not isinstance(seg, SpeechSegment):
                    continue
                try:
                    result = await self._loop.run_in_executor(None, self._stt.transcribe, seg)
                except Exception as exc:  # noqa: BLE001
                    logger.error(f"STT error: {exc}")
                    continue
                if result is None:
                    continue
                try:
                    sub = self._sentence_builder.feed(result)
                except Exception as exc:  # noqa: BLE001
                    logger.error(f"Sentence builder error: {exc}")
                    continue
                if sub is not None:
                    await self._sub_q.put(sub)
        finally:
            await self._sub_q.put(_SENTINEL)
            logger.info("stt_stage done")

    async def _translation_stage(self) -> None:
        sd = self.config.subtitle
        try:
            while True:
                sub = await self._sub_q.get()
                if sub is _SENTINEL:
                    break
                if not isinstance(sub, Subtitle):
                    continue
                # duplicate suppression (T020)
                if sd.dedup_enabled and is_duplicate(sub.original, self._recent_originals, sd.dedup_threshold):
                    continue
                self._recent_originals.append(sub.original)
                if len(self._recent_originals) > 50:
                    self._recent_originals.pop(0)

                if self._translation is None:
                    # 翻译已禁用:直接把识别到的原文作为字幕展示
                    trans = None
                else:
                    try:
                        trans = await self._loop.run_in_executor(None, self._translation.translate, sub.original)
                    except Exception as exc:  # noqa: BLE001
                        logger.error(f"Translation error: {exc}")
                        trans = None

                if trans is None:
                    # degradation: show original only (design §18)
                    item = OverlayItem(original=sub.original, translated="")
                    rec = HistoryRecord(
                        original=sub.original,
                        translated="",
                        recognition_latency=sub.recognition_latency,
                        translation_latency=0.0,
                    )
                else:
                    item = OverlayItem(original=sub.original, translated=trans.translated_text)
                    rec = HistoryRecord(
                        original=sub.original,
                        translated=trans.translated_text,
                        recognition_latency=sub.recognition_latency,
                        translation_latency=trans.latency,
                    )
                try:
                    self.bridge.push(item)
                except Exception as exc:  # noqa: BLE001
                    logger.error(f"Overlay push error: {exc}")
                await self._history_q.put(rec)
        finally:
            await self._history_q.put(_SENTINEL)
            logger.info("translation_stage done")

    async def _history_stage(self) -> None:
        try:
            while True:
                rec = await self._history_q.get()
                if rec is _SENTINEL:
                    break
                if not isinstance(rec, HistoryRecord):
                    continue
                try:
                    await self._loop.run_in_executor(None, self.storage.save_subtitle, rec)
                except Exception as exc:  # noqa: BLE001
                    logger.error(f"History save error: {exc}")
        finally:
            logger.info("history_stage done")

    async def _monitor(self) -> None:
        """Log queue depths periodically (T047)."""
        if self.config.logging.level != "DEBUG":
            # still run but quietly (no per-iteration logs)
            while self._running:
                await asyncio.sleep(5)
            return
        while self._running:
            await asyncio.sleep(5)
            logger.debug(
                f"queues audio={self._audio_q.qsize()} seg={self._seg_q.qsize()} "
                f"sub={self._sub_q.qsize()} hist={self._history_q.qsize()}"
            )
