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
