"""Registro de modelos de vídeo, contrato de providers y normalización de parámetros.

Los precios viven en `video_pricing.py` / `data/video_pricing.json`; aquí solo
viven los enums de cada modelo (duraciones, resoluciones, audio, i2v...), que
son contrato de validación y deben versionarse junto al código que los aplica.

Enums verificados el 2026-07-31 (docs oficiales de Gemini, fal.ai y PiAPI). No
inventar valores nuevos sin volver a verificar contra la fuente.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from image_mcp.video_store import VideoTask

VIDEO_STATES = ("queued", "running", "completed", "failed", "expired")


@dataclass(frozen=True)
class VideoModelSpec:
    provider: str
    model_id: str
    label: str
    durations: tuple[int, ...] | None  # valores discretos (Veo, fal)
    duration_range: tuple[int, int] | None  # rango entero inclusivo (PiAPI 4..15)
    resolutions: tuple[str, ...]
    aspect_ratios: tuple[str, ...]
    default_duration: int
    default_resolution: str
    default_aspect_ratio: str
    audio_mode: str  # "always" | "optional"
    default_audio: bool
    supports_i2v: bool
    i2v_model_id: str | None  # fal usa endpoint distinto; None = mismo endpoint
    accepts_local_image: bool
    forces_max_duration_at: tuple[str, ...]  # Veo: resoluciones que fuerzan 8s
    typical_wait: str
    notes: str
    deprecated_on: str | None


# --------------------------------------------------------------------------- #
# Registro de modelos (provider -> model_id -> spec)
# --------------------------------------------------------------------------- #

_VEO_ASPECT_RATIOS = ("16:9",)
_FAL_ASPECT_RATIOS = ("16:9",)
_PIAPI_ASPECT_RATIOS = ("16:9",)

VIDEO_MODELS: dict[str, dict[str, VideoModelSpec]] = {
    "gemini": {
        "veo-3.1-lite-generate-preview": VideoModelSpec(
            provider="gemini",
            model_id="veo-3.1-lite-generate-preview",
            label="Veo 3.1 Lite",
            durations=(4, 6, 8),
            duration_range=None,
            resolutions=("720p", "1080p"),
            aspect_ratios=_VEO_ASPECT_RATIOS,
            default_duration=4,
            default_resolution="720p",
            default_aspect_ratio="16:9",
            audio_mode="always",
            default_audio=True,
            supports_i2v=True,
            i2v_model_id=None,
            accepts_local_image=True,
            forces_max_duration_at=("1080p",),
            typical_wait="segundos a pocos minutos",
            notes=(
                "Modelo más barato de la familia Veo 3.1, recomendado para borradores. "
                "i2v requiere person_generation='allow_adult'."
            ),
            deprecated_on=None,
        ),
        "veo-3.1-fast-generate-preview": VideoModelSpec(
            provider="gemini",
            model_id="veo-3.1-fast-generate-preview",
            label="Veo 3.1 Fast",
            durations=(4, 6, 8),
            duration_range=None,
            resolutions=("720p", "1080p", "4k"),
            aspect_ratios=_VEO_ASPECT_RATIOS,
            default_duration=4,
            default_resolution="720p",
            default_aspect_ratio="16:9",
            audio_mode="always",
            default_audio=True,
            supports_i2v=True,
            i2v_model_id=None,
            accepts_local_image=True,
            forces_max_duration_at=("1080p", "4k"),
            typical_wait="segundos a pocos minutos",
            notes=(
                "Equilibrio entre coste y calidad dentro de la familia Veo 3.1. "
                "i2v requiere person_generation='allow_adult'."
            ),
            deprecated_on=None,
        ),
        "veo-3.1-generate-preview": VideoModelSpec(
            provider="gemini",
            model_id="veo-3.1-generate-preview",
            label="Veo 3.1",
            durations=(4, 6, 8),
            duration_range=None,
            resolutions=("720p", "1080p", "4k"),
            aspect_ratios=_VEO_ASPECT_RATIOS,
            default_duration=4,
            default_resolution="720p",
            default_aspect_ratio="16:9",
            audio_mode="always",
            default_audio=True,
            supports_i2v=True,
            i2v_model_id=None,
            accepts_local_image=True,
            forces_max_duration_at=("1080p", "4k"),
            typical_wait="minutos",
            notes=(
                "Modelo Veo 3.1 de mayor calidad, el más caro de la familia. "
                "i2v requiere person_generation='allow_adult'."
            ),
            deprecated_on=None,
        ),
    },
    "fal": {
        "fal-ai/ltx-2.3/text-to-video/fast": VideoModelSpec(
            provider="fal",
            model_id="fal-ai/ltx-2.3/text-to-video/fast",
            label="LTX-2.3 Fast (texto a vídeo)",
            durations=(6, 8, 10, 12, 14, 16, 18, 20),
            duration_range=None,
            resolutions=("1080p", "1440p", "2160p"),
            aspect_ratios=_FAL_ASPECT_RATIOS,
            default_duration=6,
            default_resolution="1080p",
            default_aspect_ratio="16:9",
            audio_mode="optional",
            default_audio=True,
            supports_i2v=True,
            i2v_model_id="fal-ai/ltx-2.3/image-to-video/fast",
            accepts_local_image=True,
            forces_max_duration_at=(),
            typical_wait="segundos a minutos",
            notes=(
                "Sucesor de LTX-2. Duraciones superiores a 10s fuerzan fps=25 y "
                "resolution='1080p'."
            ),
            deprecated_on=None,
        ),
        "fal-ai/ltx-2/text-to-video/fast": VideoModelSpec(
            provider="fal",
            model_id="fal-ai/ltx-2/text-to-video/fast",
            label="LTX-2 Fast (texto a vídeo, deprecado)",
            durations=(6, 8, 10, 12, 14, 16, 18, 20),
            duration_range=None,
            resolutions=("1080p",),
            aspect_ratios=_FAL_ASPECT_RATIOS,
            default_duration=6,
            default_resolution="1080p",
            default_aspect_ratio="16:9",
            audio_mode="optional",
            default_audio=True,
            supports_i2v=False,
            i2v_model_id=None,
            accepts_local_image=False,
            forces_max_duration_at=(),
            typical_wait="segundos a minutos",
            notes="Deprecado el 2026-08-15 en favor de LTX-2.3, usar solo por compatibilidad.",
            deprecated_on="2026-08-15",
        ),
    },
    "piapi": {
        "seedance-2-fast": VideoModelSpec(
            provider="piapi",
            model_id="seedance-2-fast",
            label="Seedance 2 Fast",
            durations=None,
            duration_range=(4, 15),
            resolutions=("480p", "720p"),
            aspect_ratios=_PIAPI_ASPECT_RATIOS,
            default_duration=5,
            default_resolution="480p",
            default_aspect_ratio="16:9",
            audio_mode="optional",
            default_audio=True,
            supports_i2v=True,
            i2v_model_id=None,
            accepts_local_image=False,
            forces_max_duration_at=(),
            typical_wait="minutos (hasta horas entre 09:00 y 15:00 GMT)",
            notes=(
                "Modelo más barato de PiAPI, default 480p. Para render final pide "
                "resolution='720p' explícito. i2v solo admite imagen por URL pública."
            ),
            deprecated_on=None,
        ),
        "seedance-2": VideoModelSpec(
            provider="piapi",
            model_id="seedance-2",
            label="Seedance 2",
            durations=None,
            duration_range=(4, 15),
            resolutions=("480p", "720p", "1080p"),
            aspect_ratios=_PIAPI_ASPECT_RATIOS,
            default_duration=5,
            default_resolution="480p",
            default_aspect_ratio="16:9",
            audio_mode="optional",
            default_audio=True,
            supports_i2v=True,
            i2v_model_id=None,
            accepts_local_image=False,
            forces_max_duration_at=(),
            typical_wait="minutos (hasta horas entre 09:00 y 15:00 GMT)",
            notes="Calidad superior a Fast, único modelo PiAPI con 1080p. i2v solo por URL pública.",
            deprecated_on=None,
        ),
        "seedance-2-mini": VideoModelSpec(
            provider="piapi",
            model_id="seedance-2-mini",
            label="Seedance 2 Mini",
            durations=None,
            duration_range=(4, 15),
            resolutions=("480p", "720p"),
            aspect_ratios=_PIAPI_ASPECT_RATIOS,
            default_duration=5,
            default_resolution="480p",
            default_aspect_ratio="16:9",
            audio_mode="optional",
            default_audio=True,
            supports_i2v=True,
            i2v_model_id=None,
            accepts_local_image=False,
            forces_max_duration_at=(),
            typical_wait="minutos (hasta horas entre 09:00 y 15:00 GMT)",
            notes="Variante más económica de Seedance 2 (sin modo fast). i2v solo por URL pública.",
            deprecated_on=None,
        ),
    },
}

VIDEO_PROVIDERS: dict[str, dict[str, Any]] = {
    "gemini": {
        "default_model": "veo-3.1-lite-generate-preview",
        "key_env": "GEMINI_API_KEY",
        "models": list(VIDEO_MODELS["gemini"]),
        "notes": "Veo 3.1 vía Gemini API. Retención de vídeo estimada en 2 días.",
    },
    "fal": {
        "default_model": "fal-ai/ltx-2.3/text-to-video/fast",
        "key_env": "FAL_KEY",
        "models": list(VIDEO_MODELS["fal"]),
        "notes": "LTX vía cola REST de fal.ai. Retención de vídeo estimada en 7 días o más.",
    },
    "piapi": {
        "default_model": "seedance-2-fast",
        "key_env": "PIAPI_KEY",
        "models": list(VIDEO_MODELS["piapi"]),
        "notes": (
            "Seedance 2 vía PiAPI. PIAPI_KEY cae de vuelta a PYAPI_API_KEY si no está "
            "definida (compatibilidad con backend/.env). Retención no documentada, "
            "asumida en 3 días."
        ),
    },
}

# Default global de la tool video_generate cuando no se indica provider.
DEFAULT_PROVIDER = "gemini"


# --------------------------------------------------------------------------- #
# Contrato de provider
# --------------------------------------------------------------------------- #


@dataclass
class SubmitResult:
    native: dict[str, Any]
    raw: dict[str, Any]


@dataclass
class StatusResult:
    state: str
    progress: float | None
    error: str | None
    raw: dict[str, Any]


@dataclass
class ResultPayload:
    video_path: Path | None
    video_url: str | None
    cost_actual: dict[str, Any] | None
    raw: dict[str, Any]


class VideoProvider(Protocol):
    name: str

    async def submit(
        self, spec: VideoModelSpec, prompt: str, params: dict[str, Any]
    ) -> SubmitResult: ...

    async def status(self, task: VideoTask) -> StatusResult: ...

    async def result(self, task: VideoTask, dest_dir: Path) -> ResultPayload: ...

    def estimate_cost(
        self, model: str, duration: int, resolution: str, audio: bool
    ) -> dict[str, Any]: ...


# --------------------------------------------------------------------------- #
# Resolución de provider/modelo y normalización de parámetros
# --------------------------------------------------------------------------- #


def resolve_provider_and_model(
    provider: str | None, model: str | None
) -> tuple[str, VideoModelSpec]:
    """Resuelve provider y modelo aplicando defaults, valida que existan.

    Si `provider` es None se usa el default global (`gemini`). Si `model` es
    None se usa el modelo por defecto del provider.
    """
    chosen_provider = (provider or DEFAULT_PROVIDER).strip().lower()
    if chosen_provider not in VIDEO_MODELS:
        raise RuntimeError(
            f"Provider de vídeo desconocido: '{chosen_provider}'. "
            f"Usa: {', '.join(VIDEO_MODELS)}"
        )

    models = VIDEO_MODELS[chosen_provider]
    chosen_model = model or VIDEO_PROVIDERS[chosen_provider]["default_model"]
    if chosen_model not in models:
        raise RuntimeError(
            f"Modelo '{chosen_model}' no pertenece al provider '{chosen_provider}'. "
            f"Modelos válidos: {', '.join(models)}"
        )

    return chosen_provider, models[chosen_model]


def _is_local_path(image_url: str) -> bool:
    """Distingue una ruta local de una URL pública o una data URI."""
    lowered = image_url.strip().lower()
    return not (
        lowered.startswith("http://")
        or lowered.startswith("https://")
        or lowered.startswith("data:")
    )


def _round_up_duration(spec: VideoModelSpec, duration: int, notes: list[str]) -> int:
    """Redondea `duration` hacia arriba al valor válido más cercano (clamp a [min, max])."""
    if spec.durations is not None:
        valid = spec.durations
        if duration in valid:
            return duration
        candidates = [v for v in valid if v >= duration]
        new_duration = min(candidates) if candidates else max(valid)
        notes.append(
            f"Duración {duration}s no admitida por {spec.model_id}, ajustada a "
            f"{new_duration}s (valores válidos: {', '.join(str(v) for v in valid)})."
        )
        return new_duration

    if spec.duration_range is not None:
        lo, hi = spec.duration_range
        if lo <= duration <= hi:
            return duration
        new_duration = min(max(duration, lo), hi)
        notes.append(
            f"Duración {duration}s fuera de rango para {spec.model_id}, ajustada a "
            f"{new_duration}s (rango válido: {lo}-{hi}s)."
        )
        return new_duration

    return duration  # no debería alcanzarse: todo spec define uno de los dos


def normalize_params(
    spec: VideoModelSpec,
    duration: int | None,
    resolution: str | None,
    aspect_ratio: str | None,
    audio: bool | None,
    fps: int | None,
    image_url: str | None,
) -> tuple[dict[str, Any], list[str]]:
    """Normaliza los parámetros de una petición de vídeo contra `spec`.

    Aplica, en orden: 1) defaults del spec, 2) validación de resolución,
    3) redondeo de duración, 4) forzado de 8s en Veo para resoluciones altas,
    5) fps/resolución obligatorios en fal para duraciones largas, 6) audio
    forzado si el modelo siempre lo genera, 7) validación de i2v.

    Devuelve `(params, notes)`. Lanza RuntimeError si resolution es inválida o
    si image_url no es compatible con el modelo.
    """
    notes: list[str] = []

    # 1. Defaults del spec cuando el valor es None.
    if duration is None:
        duration = spec.default_duration
    if resolution is None:
        resolution = spec.default_resolution
    if aspect_ratio is None:
        aspect_ratio = spec.default_aspect_ratio
    if audio is None:
        audio = spec.default_audio

    # 2. Resolución inválida: error explícito (nunca se normaliza en silencio).
    if resolution not in spec.resolutions:
        raise RuntimeError(
            f"Resolución '{resolution}' no válida para {spec.provider}/{spec.model_id}. "
            f"Válidas: {', '.join(spec.resolutions)}"
        )

    # 3. Duración inválida: redondeo hacia arriba, clamp, nota.
    duration = _round_up_duration(spec, duration, notes)

    # 4. Veo: ciertas resoluciones fuerzan 8s.
    if resolution in spec.forces_max_duration_at and duration != 8:
        notes.append(
            f"Resolución '{resolution}' en {spec.model_id} requiere 8s: "
            f"duration {duration}s -> 8s."
        )
        duration = 8

    # 5. fal: duraciones > 10s exigen fps=25 y resolution='1080p'.
    if spec.provider == "fal" and duration > 10:
        if fps != 25:
            notes.append(f"fal exige fps=25 para duraciones >10s: fps {fps} -> 25.")
            fps = 25
        if resolution != "1080p":
            notes.append(
                f"fal exige resolution='1080p' para duraciones >10s: "
                f"resolution '{resolution}' -> '1080p'."
            )
            resolution = "1080p"

    # 6. audio_mode == "always": forzado a True.
    if spec.audio_mode == "always" and audio is not True:
        notes.append(f"{spec.model_id} genera audio siempre: audio forzado a True.")
        audio = True

    # 7. image_url presente: valida i2v y ruta local.
    if image_url:
        if not spec.supports_i2v:
            raise RuntimeError(
                f"{spec.provider}/{spec.model_id} no soporta imagen a vídeo (i2v)."
            )
        if _is_local_path(image_url) and not spec.accepts_local_image:
            raise RuntimeError(
                f"{spec.provider}/{spec.model_id} no acepta rutas locales en image_url, "
                f"usa una URL pública."
            )

    params = {
        "duration": duration,
        "resolution": resolution,
        "aspect_ratio": aspect_ratio,
        "audio": audio,
        "fps": fps,
        "image_url": image_url,
    }
    return params, notes
