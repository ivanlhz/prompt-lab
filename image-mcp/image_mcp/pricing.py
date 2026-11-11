"""Estimación de coste por imagen.

Tarifas en USD por 1.000.000 de tokens. El coste se calcula a partir de los
tokens de uso que devuelven las APIs (más preciso que un precio plano por imagen).

⚠️ Los precios son ESTIMACIONES basadas en tarifas públicas (jul-2026) y pueden
quedar desactualizados. Puedes sobreescribir la tabla con un JSON externo vía la
variable de entorno IMAGE_MCP_PRICING_FILE (mismo formato que PRICING).

Fuentes:
- OpenAI:  https://developers.openai.com/api/docs/pricing
- Gemini:  https://ai.google.dev/gemini-api/docs/pricing
"""

from __future__ import annotations

import json
import os
from typing import Any

# rates: USD por 1M tokens
PRICING: dict[str, dict[str, float]] = {
    # OpenAI gpt-image (facturación por tokens)
    "gpt-image-2": {"text_input": 5.0, "image_input": 8.0, "image_output": 30.0},
    "gpt-image-1": {"text_input": 5.0, "image_input": 10.0, "image_output": 40.0},
    # Gemini (image output por tokens; input barato)
    "gemini-3-pro-image-preview": {"text_input": 2.0, "image_input": 2.0, "image_output": 120.0},
    "gemini-3-pro-image": {"text_input": 2.0, "image_input": 2.0, "image_output": 120.0},
    "gemini-3.1-flash-image-preview": {"text_input": 0.30, "image_input": 0.30, "image_output": 60.0},
    "gemini-nano-banana-2.1": {"text_input": 1.50, "image_input": 1.50, "image_output": 30.0},
    "gemini-2.5-flash-image": {"text_input": 0.30, "image_input": 0.30, "image_output": 30.0},
}


def _load_overrides() -> None:
    path = os.environ.get("IMAGE_MCP_PRICING_FILE")
    if not path:
        return
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            for model, rates in data.items():
                if isinstance(rates, dict):
                    PRICING.setdefault(model, {}).update(
                        {k: float(v) for k, v in rates.items()}
                    )
    except Exception:
        pass


_load_overrides()


def estimate_cost(provider: str, model: str, meta: dict[str, Any]) -> dict[str, Any]:
    """Estima el coste en USD de una generación a partir de los tokens de uso.

    Devuelve: {cost_usd, currency, is_estimate, tokens: {...}, note}
    cost_usd es None si no hay tarifa para el modelo.
    """
    rates = PRICING.get(model)
    if not rates:
        return {
            "cost_usd": None,
            "currency": "USD",
            "is_estimate": True,
            "note": f"Sin tarifa registrada para el modelo '{model}'.",
        }

    text_in = image_in = image_out = 0
    if provider == "openai":
        usage = meta.get("usage") or {}
        in_details = usage.get("input_tokens_details") or {}
        out_details = usage.get("output_tokens_details") or {}
        text_in = int(in_details.get("text_tokens", 0) or 0)
        image_in = int(in_details.get("image_tokens", 0) or 0)
        image_out = int(out_details.get("image_tokens", usage.get("output_tokens", 0)) or 0)
    else:  # gemini: el input (texto + imágenes de referencia) va agregado en prompt_tokens
        text_in = int(meta.get("prompt_tokens", 0) or 0)
        image_out = int(meta.get("candidates_tokens", 0) or 0)

    cost = (
        text_in * rates.get("text_input", 0.0)
        + image_in * rates.get("image_input", 0.0)
        + image_out * rates.get("image_output", 0.0)
    ) / 1_000_000.0

    return {
        "cost_usd": round(cost, 6),
        "currency": "USD",
        "is_estimate": True,
        "tokens": {
            "text_input": text_in,
            "image_input": image_in,
            "image_output": image_out,
        },
        "rates_per_1m": rates,
        "note": "Estimación basada en tokens de uso y tarifas públicas (jul-2026).",
    }
