# DUPLICADO: si tocas un precio o campo de esta tabla, tocalo tambien en
# backend/app/video/pricing.py y backend/app/video/data/video_pricing.json.
# OJO: el env var de override DIFIERE entre copias: aqui es IMAGE_MCP_VIDEO_PRICING_FILE,
# en backend es VIDEO_PRICING_OVERRIDE_FILE (no son el mismo nombre).
"""Estimación de coste por vídeo.

Tarifas en USD por segundo, por provider/modelo/resolución. A diferencia de
`pricing.py` (imágenes, facturado por tokens), los providers de vídeo cobran
por segundo de clip generado, así que la tabla vive en un JSON de datos
(`data/video_pricing.json`) versionado junto al código.

⚠️ Los precios son ESTIMACIONES basadas en tarifas públicas (jul-2026) y pueden
quedar desactualizadas. Puedes sobreescribir la tabla con un JSON externo vía la
variable de entorno IMAGE_MCP_VIDEO_PRICING_FILE (mismo esquema que el JSON del
paquete: el override hace deep-merge sobre la tabla base y gana en caso de
conflicto).

Fuentes: ver "source_note" dentro de data/video_pricing.json.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

_PRICING_FILE = Path(__file__).resolve().parent / "data" / "video_pricing.json"


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Fusiona `override` sobre `base` recursivamente: gana `override` en cada hoja."""
    merged = dict(base)
    for key, value in override.items():
        existing = merged.get(key)
        if isinstance(existing, dict) and isinstance(value, dict):
            merged[key] = _deep_merge(existing, value)
        else:
            merged[key] = value
    return merged


def _load_video_pricing() -> dict[str, Any]:
    with _PRICING_FILE.open("r", encoding="utf-8") as f:
        data: dict[str, Any] = json.load(f)

    override_path = os.environ.get("IMAGE_MCP_VIDEO_PRICING_FILE")
    if override_path:
        try:
            with open(override_path, "r", encoding="utf-8") as f:
                override = json.load(f)
            if isinstance(override, dict):
                data = _deep_merge(data, override)
        except Exception:
            pass

    return data


VIDEO_PRICING: dict[str, Any] = _load_video_pricing()


def price_per_second(
    provider: str, model: str, resolution: str, audio: bool
) -> float | None:
    """Precio en USD por segundo de clip, incluyendo el recargo de audio si aplica.

    Devuelve None si no hay tarifa registrada para esa combinación de
    provider/modelo/resolución.
    """
    provider_table = VIDEO_PRICING.get("providers", {}).get(provider)
    if not provider_table:
        return None
    model_table = provider_table.get(model)
    if not model_table:
        return None
    base = model_table.get("by_resolution", {}).get(resolution)
    if base is None:
        return None
    surcharge = model_table.get("audio_surcharge", 0.0) if audio else 0.0
    return float(base) + float(surcharge)


def estimate_video_cost(
    provider: str, model: str, duration: int, resolution: str, audio: bool
) -> dict[str, Any]:
    """Estima el coste en USD de un clip a partir de la tabla de precios.

    Devuelve: {cost_usd, currency, is_estimate, price_per_second, duration_seconds,
    resolution, audio, pricing_updated, note}. cost_usd es None si no hay tarifa
    para (provider, model, resolution).
    """
    price = price_per_second(provider, model, resolution, audio)
    updated = VIDEO_PRICING.get("updated", "")
    if price is None:
        return {
            "cost_usd": None,
            "currency": VIDEO_PRICING.get("currency", "USD"),
            "is_estimate": True,
            "price_per_second": None,
            "duration_seconds": duration,
            "resolution": resolution,
            "audio": audio,
            "pricing_updated": updated,
            "note": (
                f"Sin tarifa registrada para {provider}/{model} en resolución "
                f"'{resolution}'."
            ),
        }

    cost = round(price * duration, 6)
    return {
        "cost_usd": cost,
        "currency": VIDEO_PRICING.get("currency", "USD"),
        "is_estimate": True,
        "price_per_second": price,
        "duration_seconds": duration,
        "resolution": resolution,
        "audio": audio,
        "pricing_updated": updated,
        "note": f"Estimación basada en tarifa pública por segundo ({updated}).",
    }


def points_to_usd(points: int) -> float:
    """Convierte puntos de PiAPI a USD según `piapi_points_per_usd` de la tabla."""
    points_per_usd = VIDEO_PRICING.get("piapi_points_per_usd", 1)
    return points / points_per_usd
