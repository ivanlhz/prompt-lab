"""Excepcion de dominio para el subsistema de video.

Se traduce a la envoltura HTTP `{"detail": {"code", "message", "context"}}`
definida en la seccion 3 de docs/VIDEO_TEAM_PLAN.md, en routers/video.py.
"""

from __future__ import annotations

from typing import Any


class VideoError(Exception):
    def __init__(self, code: str, message: str, context: dict[str, Any] | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.context = context or {}


class ProviderKeyMissing(RuntimeError):
    """Raised by a video adapter when its required API key is not configured.

    video_service.py catches this specifically to set
    error_code='provider_key_missing' on the failed task, instead of matching
    a substring of the exception message (fragile: a translation or wording
    change would silently break that classification).
    """

    def __init__(self, message: str):
        super().__init__(message)
