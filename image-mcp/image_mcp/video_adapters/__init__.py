"""Adaptadores de vídeo por provider (Gemini/Veo, fal, PiAPI).

`build_adapter` usa imports perezosos por provider: importar el paquete no
arrastra los SDKs de todos los providers y un fallo de dependencia de uno no
tumba a los demás.
"""

from __future__ import annotations

from image_mcp.video_providers import VideoProvider


def build_adapter(provider: str) -> VideoProvider:
    """Construye el adaptador del provider indicado ('gemini' | 'fal' | 'piapi')."""
    name = (provider or "").strip().lower()
    if name == "gemini":
        from image_mcp.video_adapters.gemini_veo import GeminiVeoAdapter

        return GeminiVeoAdapter()
    if name == "fal":
        from image_mcp.video_adapters.fal import FalAdapter

        return FalAdapter()
    if name == "piapi":
        from image_mcp.video_adapters.piapi import PiapiAdapter

        return PiapiAdapter()
    raise RuntimeError(
        f"Provider de vídeo desconocido: '{provider}'. Usa: gemini, fal, piapi"
    )
