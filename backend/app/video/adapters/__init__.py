"""Adaptadores de video por provider (Gemini/Veo, fal, PiAPI, mock).

Portado de image-mcp/image_mcp/video_adapters/__init__.py. `build_adapter` usa
imports perezosos por provider: importar el paquete no arrastra los SDKs de
todos los providers y un fallo de dependencia de uno no tumba a los demas.
"""

from __future__ import annotations

from app.video.providers import VideoProvider


def build_adapter(provider: str) -> VideoProvider:
    """Construye el adaptador del provider indicado ('gemini' | 'fal' | 'piapi' | 'mock')."""
    name = (provider or "").strip().lower()
    if name == "gemini":
        from app.video.adapters.gemini_veo import GeminiVeoAdapter

        return GeminiVeoAdapter()
    if name == "fal":
        from app.video.adapters.fal import FalAdapter

        return FalAdapter()
    if name == "piapi":
        from app.video.adapters.piapi import PiapiAdapter

        return PiapiAdapter()
    if name == "mock":
        from app.video.adapters.mock import MockAdapter

        return MockAdapter()
    raise RuntimeError(
        f"Provider de video desconocido: '{provider}'. Usa: gemini, fal, piapi, mock"
    )
