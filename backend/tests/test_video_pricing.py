"""Tests de app.video.pricing: carga del JSON, precio por segundo y override.

Portado de image-mcp/tests/test_video_pricing.py con imports adaptados a
app.video y el override renombrado de IMAGE_MCP_VIDEO_PRICING_FILE a
VIDEO_PRICING_OVERRIDE_FILE (ver docstring de app/video/pricing.py).
"""

from __future__ import annotations

import json

from app.video import pricing as video_pricing


def test_carga_json_del_paquete():
    assert video_pricing.VIDEO_PRICING["schema_version"] == 1
    assert video_pricing.VIDEO_PRICING["updated"] == "2026-07"
    assert "gemini" in video_pricing.VIDEO_PRICING["providers"]
    assert "fal" in video_pricing.VIDEO_PRICING["providers"]
    assert "piapi" in video_pricing.VIDEO_PRICING["providers"]


def test_price_per_second_por_resolucion():
    assert video_pricing.price_per_second(
        "gemini", "veo-3.1-lite-generate-preview", "720p", audio=False
    ) == 0.05
    assert video_pricing.price_per_second(
        "gemini", "veo-3.1-lite-generate-preview", "1080p", audio=False
    ) == 0.08
    assert video_pricing.price_per_second(
        "piapi", "seedance-2-fast", "480p", audio=True
    ) == 0.08


def test_price_per_second_tarifa_ausente_devuelve_none():
    # veo-3.1-lite no tiene tarifa para 4k (solo lo tienen fast y pro).
    assert video_pricing.price_per_second(
        "gemini", "veo-3.1-lite-generate-preview", "4k", audio=False
    ) is None
    assert video_pricing.price_per_second(
        "gemini", "modelo-inexistente", "720p", audio=False
    ) is None
    assert video_pricing.price_per_second(
        "provider-inexistente", "x", "720p", audio=False
    ) is None


def test_estimate_video_cost_calcula_coste_total():
    # Validacion de la Fase 0 del plan: Seedance Fast 5s 480p = $0.40.
    result = video_pricing.estimate_video_cost(
        "piapi", "seedance-2-fast", duration=5, resolution="480p", audio=True
    )
    assert result["cost_usd"] == 0.40
    assert result["price_per_second"] == 0.08
    assert result["duration_seconds"] == 5
    assert result["is_estimate"] is True
    assert result["currency"] == "USD"


def test_estimate_video_cost_sin_tarifa_devuelve_cost_usd_none():
    result = video_pricing.estimate_video_cost(
        "gemini", "veo-3.1-lite-generate-preview", duration=6, resolution="4k", audio=False
    )
    assert result["cost_usd"] is None
    assert "note" in result


def test_override_por_env_hace_deep_merge(tmp_path, monkeypatch):
    override_file = tmp_path / "video_pricing_override.json"
    override_file.write_text(
        json.dumps(
            {
                "providers": {
                    "gemini": {
                        "veo-3.1-lite-generate-preview": {
                            "by_resolution": {"720p": 0.99}
                        }
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("VIDEO_PRICING_OVERRIDE_FILE", str(override_file))

    merged = video_pricing._load_video_pricing()

    # El override gana en la hoja modificada...
    assert merged["providers"]["gemini"]["veo-3.1-lite-generate-preview"][
        "by_resolution"
    ]["720p"] == 0.99
    # ...pero el resto de la tabla base sobrevive al deep-merge.
    assert merged["providers"]["gemini"]["veo-3.1-lite-generate-preview"][
        "by_resolution"
    ]["1080p"] == 0.08
    assert merged["providers"]["fal"]["fal-ai/ltx-2.3/text-to-video/fast"][
        "by_resolution"
    ]["1080p"] == 0.06


def test_points_to_usd():
    assert video_pricing.points_to_usd(10_000_000) == 1.0
    assert video_pricing.points_to_usd(5_000_000) == 0.5
