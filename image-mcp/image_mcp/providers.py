"""Providers de generación/edición de imágenes.

Autocontenido (no depende del backend FastAPI). La lógica está alineada con
backend/app/providers/{gemini,openai}.py del proyecto prompt-lab.
"""

from __future__ import annotations

import asyncio
import base64
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from image_mcp.config import config


@dataclass
class ImageResult:
    image_data: bytes
    image_format: str  # "png", "jpg", "webp"
    meta: dict[str, Any] = field(default_factory=dict)


# --------------------------------------------------------------------------- #
# Gemini (Nano Banana)
# --------------------------------------------------------------------------- #

# Orden por calidad (mejor primero). El primero es el default recomendado.
GEMINI_MODELS = [
    "gemini-3-pro-image-preview",       # flagship: mejor calidad y texto
    "gemini-3-pro-image",               # Pro estable (sin preview), misma calidad
    "gemini-nano-banana-2.1",           # Nano Banana 2.1: barato y obedece bien el encuadre (probado 11/11/2026)
    "gemini-3.1-flash-image-preview",   # buen equilibrio calidad/velocidad
    "gemini-2.5-flash-image",           # más rápido/barato, calidad menor
]

_REFERENCE_LABELS = [
    "[IMAGE 1 — PRIMARY SOURCE: base image. Preserve faces, poses, objects and composition EXACTLY from this image.]",
    "[IMAGE 2 — COLOR REFERENCE ONLY: use ONLY to extract the color palette. Do NOT copy faces, poses or composition.]",
    "[IMAGE 3 — ADDITIONAL REFERENCE]",
    "[IMAGE 4 — ADDITIONAL REFERENCE]",
]


async def generate_gemini(
    prompt: str,
    model: str,
    image_paths: list[Path] | None = None,
    aspect_ratio: str | None = None,
    image_size: str | None = None,
    temperature: float | None = None,
) -> ImageResult:
    if not config.GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY no está configurada")

    from google import genai
    from google.genai import types

    http_options = None
    if config.GEMINI_API_BASE_URL:
        http_options = types.HttpOptions(base_url=config.GEMINI_API_BASE_URL)
    client = genai.Client(api_key=config.GEMINI_API_KEY, http_options=http_options)

    safety_settings = [
        types.SafetySetting(category=c, threshold="BLOCK_ONLY_HIGH")
        for c in (
            "HARM_CATEGORY_HARASSMENT",
            "HARM_CATEGORY_HATE_SPEECH",
            "HARM_CATEGORY_SEXUALLY_EXPLICIT",
            "HARM_CATEGORY_DANGEROUS_CONTENT",
        )
    ]

    parts: list[Any] = []
    if image_paths:
        for i, image_path in enumerate(image_paths):
            if len(image_paths) > 1 and i < len(_REFERENCE_LABELS):
                parts.append(types.Part.from_text(text=_REFERENCE_LABELS[i]))
            image_bytes = image_path.read_bytes()
            mime = f"image/{image_path.suffix.lstrip('.').replace('jpg', 'jpeg')}"
            parts.append(types.Part.from_bytes(data=image_bytes, mime_type=mime))
    parts.append(types.Part.from_text(text=prompt))

    image_config_kwargs: dict[str, Any] = {}
    if aspect_ratio:
        image_config_kwargs["aspect_ratio"] = aspect_ratio
    if image_size:
        image_config_kwargs["image_size"] = image_size

    generation_config: dict[str, Any] = {"safety_settings": safety_settings}
    if image_config_kwargs:
        generation_config["image_config"] = types.ImageConfig(**image_config_kwargs)
    if temperature is not None:
        generation_config["temperature"] = temperature

    def _call_sync():
        return client.models.generate_content(
            model=model,
            contents=parts,
            config=types.GenerateContentConfig(**generation_config),
        )

    response = await asyncio.to_thread(_call_sync)

    candidates = response.candidates or []
    if not candidates:
        raise RuntimeError("Gemini no devolvió candidatos (posible bloqueo de seguridad)")

    first = candidates[0]
    content = first.content
    resp_parts = content.parts if content and content.parts else []

    for part in resp_parts:
        if part.inline_data is not None:
            image_data = part.inline_data.data
            if isinstance(image_data, str):
                image_data = base64.b64decode(image_data)
            image_format = part.inline_data.mime_type.split("/")[-1].replace("jpeg", "jpg")
            meta: dict[str, Any] = {
                "provider": "gemini",
                "model": model,
                "finish_reason": str(first.finish_reason) if first.finish_reason else None,
            }
            if response.usage_metadata:
                um = response.usage_metadata
                meta["prompt_tokens"] = um.prompt_token_count
                meta["candidates_tokens"] = um.candidates_token_count
                meta["total_tokens"] = um.total_token_count
            return ImageResult(image_data=image_data, image_format=image_format, meta=meta)

    # Sin imagen: intenta explicar el motivo (texto o finish_reason).
    text_bits = [p.text for p in resp_parts if getattr(p, "text", None)]
    reason = str(first.finish_reason) if first.finish_reason else "desconocido"
    detail = " ".join(text_bits).strip()
    raise RuntimeError(
        f"Gemini no devolvió imagen (finish_reason={reason})."
        + (f" Detalle: {detail}" if detail else "")
    )


# --------------------------------------------------------------------------- #
# OpenAI (gpt-image)
# --------------------------------------------------------------------------- #

# Orden por calidad (mejor primero). El primero es el default recomendado.
OPENAI_MODELS = ["gpt-image-2", "gpt-image-1"]

_OPENAI_SIZES = {"1024x1024", "1536x1024", "1024x1536", "auto"}

# gpt-image-2 acepta resoluciones arbitrarias "ANCHOxALTO": ambos lados multiplos
# de 16, relacion de aspecto entre 1:3 y 3:1 y un presupuesto de pixeles/lado
# equivalente a 3840x2160. gpt-image-1 solo admite las tres medidas estandar.
_OPENAI_MAX_EDGE = 3840
_OPENAI_MAX_PIXELS = 3840 * 2160
_OPENAI_CUSTOM_SIZE_RE = re.compile(r"^(\d{2,5})x(\d{2,5})$")


def _supports_custom_size(model: str | None) -> bool:
    return str(model or "").strip().lower().startswith("gpt-image-2")


def _validate_openai_custom_size(width: int, height: int) -> None:
    if width % 16 or height % 16:
        raise RuntimeError(
            f"gpt-image-2 requiere lados multiplos de 16 (recibido {width}x{height})"
        )
    if not (1 / 3) <= width / height <= 3:
        raise RuntimeError(
            f"gpt-image-2 requiere una relacion de aspecto entre 1:3 y 3:1 "
            f"(recibido {width}x{height})"
        )
    if max(width, height) > _OPENAI_MAX_EDGE or width * height > _OPENAI_MAX_PIXELS:
        raise RuntimeError(
            f"gpt-image-2 no admite {width}x{height}: excede el limite de "
            f"{_OPENAI_MAX_EDGE}px por lado / {_OPENAI_MAX_PIXELS} pixeles"
        )


def _normalize_openai_size(
    image_size: str | None,
    aspect_ratio: str | None,
    model: str | None = None,
) -> str:
    v = str(image_size or "").strip().lower()
    custom = _OPENAI_CUSTOM_SIZE_RE.match(v)
    if v in _OPENAI_SIZES:
        size = v
    elif custom:
        width, height = int(custom.group(1)), int(custom.group(2))
        if not _supports_custom_size(model):
            raise RuntimeError(
                f"El modelo {model or '(sin modelo)'} solo admite "
                f"1024x1024, 1536x1024, 1024x1536 o auto (recibido {v})"
            )
        _validate_openai_custom_size(width, height)
        size = f"{width}x{height}"
    elif v in ("1k", "1024", "square", "1:1"):
        size = "1024x1024"
    elif v in ("portrait", "9:16"):
        size = "1024x1536"
    elif v in ("landscape", "16:9"):
        size = "1536x1024"
    elif v == "4:5" and _supports_custom_size(model):
        size = "2048x2560"
    else:
        size = "auto"

    if size == "auto" and aspect_ratio:
        a = str(aspect_ratio).strip().lower()
        if a in ("1:1", "square"):
            size = "1024x1024"
        elif a in ("16:9", "landscape"):
            size = "1536x1024"
        elif a in ("9:16", "portrait"):
            size = "1024x1536"
        # 4:5 no tiene equivalente estandar: solo gpt-image-2.
        elif a == "4:5" and _supports_custom_size(model):
            size = "2048x2560"
    return size


def _normalize_output_format(value: Any) -> str:
    v = str(value or "").strip().lower()
    if v in ("jpg", "jpeg"):
        return "jpeg"
    if v in ("png", "webp"):
        return v
    return "png"


async def generate_openai(
    prompt: str,
    model: str,
    image_paths: list[Path] | None = None,
    aspect_ratio: str | None = None,
    image_size: str | None = None,
    quality: str | None = None,
    background: str | None = None,
    output_format: str | None = None,
) -> ImageResult:
    if not config.OPENAI_API_KEY:
        raise RuntimeError("OPENAI_API_KEY no está configurada")
    if not prompt.strip():
        raise RuntimeError("El prompt está vacío")

    from openai import OpenAI

    client = OpenAI(api_key=config.OPENAI_API_KEY)

    params: dict[str, Any] = {
        "size": _normalize_openai_size(image_size, aspect_ratio, model)
    }
    out_fmt = _normalize_output_format(output_format)
    params["output_format"] = out_fmt
    if quality:
        params["quality"] = quality
    if background:
        params["background"] = background

    def _call_sync():
        if image_paths:
            files = [p.open("rb") for p in image_paths]
            try:
                return client.images.edit(model=model, image=files, prompt=prompt, **params)
            finally:
                for f in files:
                    try:
                        f.close()
                    except Exception:
                        pass
        return client.images.generate(model=model, prompt=prompt, **params)

    result = await asyncio.to_thread(_call_sync)

    data = getattr(result, "data", None) or []
    if not data:
        raise RuntimeError("OpenAI no devolvió datos de imagen")
    b64 = getattr(data[0], "b64_json", None)
    if not b64:
        raise RuntimeError("La respuesta de OpenAI no incluye b64_json")

    image_bytes = base64.b64decode(b64)
    image_format = "jpg" if out_fmt == "jpeg" else out_fmt
    meta: dict[str, Any] = {
        "provider": "openai",
        "model": model,
        "size": params.get("size"),
        "output_format": out_fmt,
    }
    usage = getattr(result, "usage", None)
    if usage is not None:
        try:
            meta["usage"] = usage.model_dump()
        except Exception:
            meta["usage"] = str(usage)
    return ImageResult(image_data=image_bytes, image_format=image_format, meta=meta)


# --------------------------------------------------------------------------- #
# Registro / metadatos
# --------------------------------------------------------------------------- #

PROVIDERS: dict[str, dict[str, Any]] = {
    "gemini": {
        "models": GEMINI_MODELS,
        "default_model": GEMINI_MODELS[0],       # gemini-3-pro-image-preview (recomendado)
        "default_image_size": "2K",              # alta resolución por defecto
        "default_aspect_ratio": "1:1",
        "supports_edit": True,
        "params": ["aspect_ratio", "image_size", "temperature"],
        "notes": "Nano Banana. aspect_ratio '1:1','4:5','16:9','9:16'... image_size '1K','2K','4K'.",
    },
    "openai": {
        "models": OPENAI_MODELS,
        "default_model": OPENAI_MODELS[0],       # gpt-image-2 (recomendado)
        "default_image_size": "1024x1024",
        "default_aspect_ratio": None,
        "default_quality": "high",               # máxima calidad por defecto
        "supports_edit": True,
        "params": ["image_size", "aspect_ratio", "quality", "background", "output_format"],
        "notes": (
            "gpt-image. size: 1024x1024|1536x1024|1024x1536|auto. "
            "gpt-image-2 ademas acepta ANCHOxALTO libre (lados multiplos de 16, "
            "aspecto 1:3..3:1), p.ej. 2048x2560 para 4:5. "
            "quality: low|medium|high|auto."
        ),
    },
}
