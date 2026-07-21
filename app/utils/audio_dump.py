"""音频 dump 工具。

把 SpeechSegment 的 int16 PCM 写到标准 wav 文件,便于人工听检切片效果。
写文件失败只打 warning,不抛出异常,以免影响主流程。
"""

from __future__ import annotations

import wave
from datetime import datetime
from pathlib import Path
from typing import Optional

from app.models.data import SpeechSegment
from app.utils.logging import get_logger

logger = get_logger("vad.dump")


def save_segment_wav(
    segment: SpeechSegment,
    dump_dir: str | Path,
    counter: int,
) -> Optional[Path]:
    """把 segment 写到 wav 文件,返回写入路径(失败返回 None)。

    文件名格式:``seg_{counter:04d}_{HHMMSS_mmm}_{duration:.2f}s.wav``
    包含序号、时间戳、时长,便于按时间顺序听检和分类。
    """
    try:
        out_dir = Path(dump_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%H%M%S_%f")[:-3]  # 毫秒
        duration = segment.pcm.shape[0] / segment.sample_rate if segment.sample_rate else 0.0
        path = out_dir / f"seg_{counter:04d}_{stamp}_{duration:.2f}s.wav"
        with wave.open(str(path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)  # int16
            wf.setframerate(segment.sample_rate)
            wf.writeframes(segment.pcm.tobytes())
        return path
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"Failed to dump segment to {dump_dir}: {exc}")
        return None