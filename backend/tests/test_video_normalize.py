"""Tests de app.video.providers: resolucion de provider/modelo y normalize_params.

Portado de image-mcp/tests/test_video_normalize.py (ver seccion 4.1 punto 14
de docs/VIDEO_TEAM_PLAN.md), con los imports adaptados a app.video y las
aserciones de contenido de las notas ampliadas para fijar en ingles (review
del techlead sobre F-018: normalization_notes es una cadena que el frontend
pinta tal cual, no puede quedar en castellano).
"""

from __future__ import annotations

import pytest

from app.video.providers import (
    VIDEO_MODELS,
    normalize_params,
    resolve_provider_and_model,
)

VEO_LITE = VIDEO_MODELS["gemini"]["veo-3.1-lite-generate-preview"]
VEO_FAST = VIDEO_MODELS["gemini"]["veo-3.1-fast-generate-preview"]
LTX_23_FAST = VIDEO_MODELS["fal"]["fal-ai/ltx-2.3/text-to-video/fast"]
SEEDANCE_FAST = VIDEO_MODELS["piapi"]["seedance-2-fast"]


# --------------------------------------------------------------------------- #
# resolve_provider_and_model
# --------------------------------------------------------------------------- #


def test_resolve_defaults_globales():
    provider, spec = resolve_provider_and_model(None, None)
    assert provider == "gemini"
    assert spec.model_id == "veo-3.1-lite-generate-preview"


def test_resolve_default_model_por_provider():
    _, spec_fal = resolve_provider_and_model("fal", None)
    assert spec_fal.model_id == "fal-ai/ltx-2.3/text-to-video/fast"

    _, spec_piapi = resolve_provider_and_model("piapi", None)
    assert spec_piapi.model_id == "seedance-2-fast"


def test_resolve_provider_desconocido():
    with pytest.raises(RuntimeError):
        resolve_provider_and_model("desconocido", None)


def test_resolve_modelo_no_pertenece_al_provider():
    with pytest.raises(RuntimeError):
        resolve_provider_and_model("gemini", "seedance-2-fast")


def test_defaults_por_modelo_coinciden_con_la_tabla():
    assert VEO_LITE.default_duration == 4
    assert VEO_LITE.default_resolution == "720p"
    assert VEO_LITE.default_aspect_ratio == "16:9"
    assert VEO_LITE.audio_mode == "always"

    assert LTX_23_FAST.default_duration == 6
    assert LTX_23_FAST.default_resolution == "1080p"

    assert SEEDANCE_FAST.default_duration == 5
    assert SEEDANCE_FAST.default_resolution == "480p"


# --------------------------------------------------------------------------- #
# normalize_params: redondeo de duracion (regla 3)
# --------------------------------------------------------------------------- #


def test_duracion_5_en_veo_se_redondea_a_6_con_nota():
    params, notes = normalize_params(
        VEO_LITE, duration=5, resolution=None, aspect_ratio=None, audio=None, fps=None,
        image_url=None,
    )
    assert params["duration"] == 6
    assert any("6s" in n for n in notes)
    assert any(n.startswith("Duration") for n in notes)


def test_duracion_5_en_fal_se_redondea_a_6_con_nota():
    params, notes = normalize_params(
        LTX_23_FAST, duration=5, resolution=None, aspect_ratio=None, audio=None, fps=None,
        image_url=None,
    )
    assert params["duration"] == 6
    assert len(notes) >= 1


def test_duracion_5_en_piapi_no_ajusta_ni_anota():
    params, notes = normalize_params(
        SEEDANCE_FAST, duration=5, resolution=None, aspect_ratio=None, audio=None, fps=None,
        image_url=None,
    )
    assert params["duration"] == 5
    assert notes == []


def test_duracion_por_encima_del_rango_piapi_hace_clamp():
    params, notes = normalize_params(
        SEEDANCE_FAST, duration=30, resolution=None, aspect_ratio=None, audio=None, fps=None,
        image_url=None,
    )
    assert params["duration"] == 15
    assert len(notes) == 1


# --------------------------------------------------------------------------- #
# normalize_params: resolucion y forzado de duracion en Veo (reglas 2 y 4)
# --------------------------------------------------------------------------- #


def test_resolucion_invalida_en_fal_lanza_error_con_lista_de_validas():
    with pytest.raises(RuntimeError) as exc_info:
        normalize_params(
            LTX_23_FAST, duration=None, resolution="720p", aspect_ratio=None, audio=None,
            fps=None, image_url=None,
        )
    message = str(exc_info.value)
    assert "1080p" in message
    assert "1440p" in message
    assert "2160p" in message
    assert message.startswith("Resolution")


def test_1080p_en_veo_fuerza_duracion_a_8():
    params, notes = normalize_params(
        VEO_LITE, duration=None, resolution="1080p", aspect_ratio=None, audio=None,
        fps=None, image_url=None,
    )
    assert params["resolution"] == "1080p"
    assert params["duration"] == 8
    assert any("8s" in n for n in notes)
    assert any(n.startswith("Resolution") for n in notes)


# --------------------------------------------------------------------------- #
# normalize_params: fal >10s exige fps=25 y 1080p (regla 5)
# --------------------------------------------------------------------------- #


def test_fal_duracion_mayor_a_10_fuerza_fps_y_1080p():
    params, notes = normalize_params(
        LTX_23_FAST, duration=12, resolution="1440p", aspect_ratio=None, audio=None,
        fps=None, image_url=None,
    )
    assert params["duration"] == 12
    assert params["fps"] == 25
    assert params["resolution"] == "1080p"
    assert len(notes) == 2  # una nota por fps, otra por resolution
    assert all(n.startswith("fal requires") for n in notes)


# --------------------------------------------------------------------------- #
# normalize_params: audio always (regla 6)
# --------------------------------------------------------------------------- #


def test_audio_false_en_veo_se_fuerza_a_true_con_nota():
    params, notes = normalize_params(
        VEO_LITE, duration=None, resolution=None, aspect_ratio=None, audio=False,
        fps=None, image_url=None,
    )
    assert params["audio"] is True
    assert any("audio" in n.lower() for n in notes)
    assert any("always generates audio" in n for n in notes)


def test_audio_optional_no_se_toca_en_fal():
    params, notes = normalize_params(
        LTX_23_FAST, duration=None, resolution=None, aspect_ratio=None, audio=False,
        fps=None, image_url=None,
    )
    assert params["audio"] is False
    assert notes == []


# --------------------------------------------------------------------------- #
# normalize_params: image_url / i2v (regla 7)
# --------------------------------------------------------------------------- #


def test_image_url_en_modelo_sin_i2v_lanza_error():
    ltx2 = VIDEO_MODELS["fal"]["fal-ai/ltx-2/text-to-video/fast"]
    with pytest.raises(RuntimeError, match="does not support image-to-video"):
        normalize_params(
            ltx2, duration=None, resolution=None, aspect_ratio=None, audio=None,
            fps=None, image_url="https://example.com/a.png",
        )


def test_image_url_local_en_piapi_se_rechaza():
    with pytest.raises(RuntimeError):
        normalize_params(
            SEEDANCE_FAST, duration=None, resolution=None, aspect_ratio=None, audio=None,
            fps=None, image_url="C:/tmp/foto.png",
        )


def test_image_url_publica_en_piapi_se_acepta():
    params, _ = normalize_params(
        SEEDANCE_FAST, duration=None, resolution=None, aspect_ratio=None, audio=None,
        fps=None, image_url="https://example.com/a.png",
    )
    assert params["image_url"] == "https://example.com/a.png"


def test_image_url_local_en_gemini_se_acepta():
    params, _ = normalize_params(
        VEO_LITE, duration=None, resolution=None, aspect_ratio=None, audio=None,
        fps=None, image_url="C:/tmp/foto.png",
    )
    assert params["image_url"] == "C:/tmp/foto.png"


# --------------------------------------------------------------------------- #
# normalize_params: first_last fuerza duration=8 en Veo fast/standard (regla 4b)
# --------------------------------------------------------------------------- #


def test_first_last_en_veo_fast_fuerza_duracion_a_8_con_nota_en_ingles():
    params, notes = normalize_params(
        VEO_FAST, duration=4, resolution="720p", aspect_ratio=None, audio=None,
        fps=None, image_url=None, mode="first_last",
    )
    assert params["duration"] == 8
    assert any("first_last" in n and "8s" in n for n in notes)
    assert any(n.startswith("first_last mode on") for n in notes)


def test_first_last_en_veo_fast_ya_en_8_no_anota():
    params, notes = normalize_params(
        VEO_FAST, duration=8, resolution="720p", aspect_ratio=None, audio=None,
        fps=None, image_url=None, mode="first_last",
    )
    assert params["duration"] == 8
    assert notes == []


def test_t2v_en_veo_fast_no_fuerza_duracion_a_8():
    """El forzado de 4b solo aplica en modo first_last, no en t2v/i2v."""
    params, notes = normalize_params(
        VEO_FAST, duration=4, resolution="720p", aspect_ratio=None, audio=None,
        fps=None, image_url=None, mode="t2v",
    )
    assert params["duration"] == 4
    assert notes == []


def test_first_last_en_fal_no_fuerza_duracion():
    """fal/piapi cobran first_last al mismo precio que t2v, sin forzar duracion
    (first_last_forces_duration=None en su spec)."""
    params, notes = normalize_params(
        LTX_23_FAST, duration=6, resolution="1080p", aspect_ratio=None, audio=None,
        fps=None, image_url=None, mode="first_last",
    )
    assert params["duration"] == 6
    assert notes == []


def test_veo_lite_y_ltx2_deprecado_no_soportan_first_last():
    ltx2 = VIDEO_MODELS["fal"]["fal-ai/ltx-2/text-to-video/fast"]
    assert VEO_LITE.supports_first_last is False
    assert ltx2.supports_first_last is False


def test_veo_fast_standard_ltx23_y_seedance_soportan_first_last():
    veo_standard = VIDEO_MODELS["gemini"]["veo-3.1-generate-preview"]
    assert VEO_FAST.supports_first_last is True
    assert VEO_FAST.first_last_forces_duration == 8
    assert veo_standard.supports_first_last is True
    assert veo_standard.first_last_forces_duration == 8
    assert LTX_23_FAST.supports_first_last is True
    assert LTX_23_FAST.first_last_forces_duration is None
    for model_id in ("seedance-2-fast", "seedance-2", "seedance-2-mini"):
        spec = VIDEO_MODELS["piapi"][model_id]
        assert spec.supports_first_last is True
        assert spec.first_last_forces_duration is None
