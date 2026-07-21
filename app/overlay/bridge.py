"""Queue -> Qt bridge (overlay queue, design §11).

The asyncio pipeline runs on a background thread and pushes :class:`OverlayItem` here.
Emitting the signal from a non-GUI thread is safe in Qt (auto queued connection), so the
overlay window receives items on the GUI thread without manual locking.
"""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from app.models.data import OverlayItem


class OverlayBridge(QObject):
    item_received = Signal(OverlayItem)

    def push(self, item: OverlayItem) -> None:
        self.item_received.emit(item)

    def clear(self) -> None:
        self.item_received.emit(OverlayItem(original="", translated=""))
