"""Audio device enumeration (T008)."""

from __future__ import annotations

from typing import List, Dict

from app.utils.logging import get_logger

logger = get_logger("audio")


def list_output_devices() -> List[Dict[str, object]]:
    """List playback (speaker) devices."""
    import soundcard as sc

    devices = []
    for sp in sc.all_speakers():
        devices.append({"id": sp.id, "name": sp.name, "channels": sp.channels, "default": sp.is_default})
    return devices


def list_loopback_devices() -> List[Dict[str, object]]:
    """List available loopback (system audio capture) devices."""
    import soundcard as sc

    devices = []
    for mic in sc.all_microphones(include_loopback=True):
        is_loop = getattr(mic, "isloopback", None)
        if is_loop:
            devices.append({"id": mic.id, "name": mic.name, "channels": mic.channels})
    return devices


def default_loopback_device() -> Dict[str, object]:
    """Return the default speaker's loopback device descriptor."""
    import soundcard as sc

    sp = sc.default_speaker()
    mic = sc.get_microphone(id=sp.id, include_loopback=True)
    return {"id": mic.id, "name": mic.name, "channels": mic.channels}
