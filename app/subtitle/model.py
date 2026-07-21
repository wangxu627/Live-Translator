"""Subtitle data model (T016).

The immutable :class:`Subtitle` / :class:`OverlayItem` definitions live in
``app.models.data``; this module re-exports them so the ``subtitle`` package owns its
public model surface.
"""

from app.models.data import OverlayItem, Subtitle

__all__ = ["Subtitle", "OverlayItem"]
