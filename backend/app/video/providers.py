"""Registro de modelos de video, contrato de providers y normalizacion de parametros.

Portado de image-mcp/image_mcp/video_providers.py (ver seccion 1.1 de
docs/VIDEO_TEAM_PLAN.md): este modulo es puro (sin dependencia de
app.config.settings) para poder probarlo exactamente igual que el original.
La resolucion consciente de settings (p.ej. el provider "mock") vive en
app/services/video_service.py.

Los precios viven en pricing.py / data/video_pricing.json; aqui solo viven los
enums de cada modelo (duraciones, resoluciones, audio, i2v...), que son
contrato de validacion y deben versionarse junto al codigo que los aplica.

Enums verificados el 2026-07-31 (docs oficiales de Gemini, fal.ai y PiAPI). No
inventar valores nuevos sin volver a verificar contra la fuente.

Regla: cualquier cadena que pueda salir por la API (normalization_notes,
mensajes de RuntimeError que video_service.py envuelve en VideoError) va en
ingles. El resto del backend ya habla ingles de cara al frontend; solo los
comentarios y docstrings internos siguen en castellano.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

VIDEO_STATES = ("queued", "running", "completed", "failed", "expired", "cancelled")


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
    supports_t2v: bool
    supports_i2v: bool
    supports_first_last: bool
    # first_last_forces_duration: 8 en veo-3.1-fast/standard (Veo exige
    # duration=8 en modo first_last); None en el resto (fal y piapi cobran
    # first_last al mismo precio que t2v, sin forzar duracion).
    first_last_forces_duration: int | None
    i2v_model_id: str | None  # fal usa endpoint distinto; None = mismo endpoint
    accepts_local_image: bool
    forces_max_duration_at: tuple[str, ...]  # Veo: resoluciones que fuerzan duracion
    forced_duration_value: int | None  # duracion a la que se fuerza (8 en Veo)
    fps_options: tuple[int, ...]  # fal: valores de fps ofrecidos en la UI
    default_fps: int | None
    supports_negative_prompt: bool
    typical_wait: str
    notes: str
    deprecated_on: str | None


# --------------------------------------------------------------------------- #
# Registro de modelos (provider -> model_id -> spec)
# --------------------------------------------------------------------------- #

_VEO_ASPECT_RATIOS = ("16:9",)
_FAL_ASPECT_RATIOS = ("16:9",)
_PIAPI_ASPECT_RATIOS = ("16:9",)
_FAL_FPS_OPTIONS = (24, 25, 48, 50)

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
            supports_t2v=True,
            supports_i2v=True,
            supports_first_last=False,
            first_last_forces_duration=None,
            i2v_model_id=None,
            accepts_local_image=True,
            forces_max_duration_at=("1080p",),
            forced_duration_value=8,
            fps_options=(),
            default_fps=None,
            supports_negative_prompt=True,
            typical_wait="seconds to a few minutes",
            notes=(
                "Cheapest model in the Veo 3.1 family, recommended for drafts. "
                "i2v requires person_generation='allow_adult'. Does not support "
                "first+last frame (only the fast and standard Veo 3.1 models do)."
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
            supports_t2v=True,
            supports_i2v=True,
            supports_first_last=True,
            first_last_forces_duration=8,
            i2v_model_id=None,
            accepts_local_image=True,
            forces_max_duration_at=("1080p", "4k"),
            forced_duration_value=8,
            fps_options=(),
            default_fps=None,
            supports_negative_prompt=True,
            typical_wait="seconds to a few minutes",
            notes=(
                "Balance of cost and quality within the Veo 3.1 family. "
                "i2v requires person_generation='allow_adult'. first+last frame "
                "forces duration=8s."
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
            supports_t2v=True,
            supports_i2v=True,
            supports_first_last=True,
            first_last_forces_duration=8,
            i2v_model_id=None,
            accepts_local_image=True,
            forces_max_duration_at=("1080p", "4k"),
            forced_duration_value=8,
            fps_options=(),
            default_fps=None,
            supports_negative_prompt=True,
            typical_wait="minutes",
            notes=(
                "Highest-quality model in the Veo 3.1 family, the most expensive. "
                "i2v requires person_generation='allow_adult'. first+last frame "
                "forces duration=8s."
            ),
            deprecated_on=None,
        ),
    },
    "fal": {
        "fal-ai/ltx-2.3/text-to-video/fast": VideoModelSpec(
            provider="fal",
            model_id="fal-ai/ltx-2.3/text-to-video/fast",
            label="LTX-2.3 Fast (texto a video)",
            durations=(6, 8, 10, 12, 14, 16, 18, 20),
            duration_range=None,
            resolutions=("1080p", "1440p", "2160p"),
            aspect_ratios=_FAL_ASPECT_RATIOS,
            default_duration=6,
            default_resolution="1080p",
            default_aspect_ratio="16:9",
            audio_mode="optional",
            default_audio=True,
            supports_t2v=True,
            supports_i2v=True,
            supports_first_last=True,
            first_last_forces_duration=None,
            i2v_model_id="fal-ai/ltx-2.3/image-to-video/fast",
            accepts_local_image=True,
            forces_max_duration_at=(),
            forced_duration_value=None,
            fps_options=_FAL_FPS_OPTIONS,
            default_fps=None,
            supports_negative_prompt=False,
            typical_wait="seconds to minutes",
            notes=(
                "Successor to LTX-2. Durations over 10s force fps=25 and "
                "resolution='1080p'. first+last frame uses end_image_url on the "
                "i2v endpoint."
            ),
            deprecated_on=None,
        ),
        "fal-ai/ltx-2/text-to-video/fast": VideoModelSpec(
            provider="fal",
            model_id="fal-ai/ltx-2/text-to-video/fast",
            label="LTX-2 Fast (text to video, deprecated)",
            durations=(6, 8, 10, 12, 14, 16, 18, 20),
            duration_range=None,
            resolutions=("1080p",),
            aspect_ratios=_FAL_ASPECT_RATIOS,
            default_duration=6,
            default_resolution="1080p",
            default_aspect_ratio="16:9",
            audio_mode="optional",
            default_audio=True,
            supports_t2v=True,
            supports_i2v=False,
            supports_first_last=False,
            first_last_forces_duration=None,
            i2v_model_id=None,
            accepts_local_image=False,
            forces_max_duration_at=(),
            forced_duration_value=None,
            fps_options=_FAL_FPS_OPTIONS,
            default_fps=None,
            supports_negative_prompt=False,
            typical_wait="seconds to minutes",
            notes="Deprecated on 2026-08-15 in favor of LTX-2.3, use only for compatibility.",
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
            supports_t2v=True,
            supports_i2v=True,
            supports_first_last=True,
            first_last_forces_duration=None,
            i2v_model_id=None,
            accepts_local_image=False,
            forces_max_duration_at=(),
            forced_duration_value=None,
            fps_options=(),
            default_fps=None,
            supports_negative_prompt=False,
            typical_wait="minutes (up to hours between 09:00 and 15:00 GMT)",
            notes=(
                "Cheapest PiAPI model, default 480p. For a final render request "
                "resolution='720p' explicitly. i2v and first+last only accept a "
                "public image URL."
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
            supports_t2v=True,
            supports_i2v=True,
            supports_first_last=True,
            first_last_forces_duration=None,
            i2v_model_id=None,
            accepts_local_image=False,
            forces_max_duration_at=(),
            forced_duration_value=None,
            fps_options=(),
            default_fps=None,
            supports_negative_prompt=False,
            typical_wait="minutes (up to hours between 09:00 and 15:00 GMT)",
            notes=(
                "Higher quality than Fast, the only PiAPI model with 1080p. i2v "
                "and first+last only accept a public image URL."
            ),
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
            supports_t2v=True,
            supports_i2v=True,
            supports_first_last=True,
            first_last_forces_duration=None,
            i2v_model_id=None,
            accepts_local_image=False,
            forces_max_duration_at=(),
            forced_duration_value=None,
            fps_options=(),
            default_fps=None,
            supports_negative_prompt=False,
            typical_wait="minutes (up to hours between 09:00 and 15:00 GMT)",
            notes=(
                "Cheaper variant of Seedance 2 (no fast mode). i2v and "
                "first+last only accept a public image URL."
            ),
            deprecated_on=None,
        ),
    },
}

VIDEO_PROVIDERS: dict[str, dict[str, Any]] = {
    "gemini": {
        "label": "Google Veo",
        "default_model": "veo-3.1-lite-generate-preview",
        "key_env": "GEMINI_API_KEY",
        "models": list(VIDEO_MODELS["gemini"]),
        "notes": "Veo 3.1 via the Gemini API. Estimated video retention: 2 days.",
    },
    "fal": {
        "label": "fal.ai (LTX)",
        "default_model": "fal-ai/ltx-2.3/text-to-video/fast",
        "key_env": "FAL_KEY",
        "models": list(VIDEO_MODELS["fal"]),
        "notes": "LTX via fal.ai's REST queue. Estimated video retention: 7 days or more.",
    },
    "piapi": {
        "label": "PiAPI (Seedance)",
        "default_model": "seedance-2-fast",
        "key_env": "PIAPI_KEY",
        "models": list(VIDEO_MODELS["piapi"]),
        "notes": (
            "Seedance 2 via PiAPI. PIAPI_KEY falls back to PYAPI_API_KEY if not "
            "set (compatible with backend/.env). Retention undocumented, assumed "
            "to be 3 days."
        ),
    },
}

# Provider mock: solo se expone si settings.VIDEO_MOCK_ENABLED (ver video_service.py).
MOCK_MODELS: dict[str, VideoModelSpec] = {
    "mock-fast": VideoModelSpec(
        provider="mock",
        model_id="mock-fast",
        label="Mock (fast)",
        durations=(4, 6, 8),
        duration_range=None,
        resolutions=("720p",),
        aspect_ratios=("16:9",),
        default_duration=4,
        default_resolution="720p",
        default_aspect_ratio="16:9",
        audio_mode="optional",
        default_audio=False,
        supports_t2v=True,
        supports_i2v=True,
        supports_first_last=True,
        first_last_forces_duration=None,
        i2v_model_id=None,
        accepts_local_image=True,
        forces_max_duration_at=(),
        forced_duration_value=None,
        fps_options=(),
        default_fps=None,
        supports_negative_prompt=True,
        typical_wait="~5 seconds",
        notes="Deterministic provider, no cost or network, completes in ~5s.",
        deprecated_on=None,
    ),
    "mock-slow": VideoModelSpec(
        provider="mock",
        model_id="mock-slow",
        label="Mock (slow)",
        durations=(4, 6, 8),
        duration_range=None,
        resolutions=("720p",),
        aspect_ratios=("16:9",),
        default_duration=4,
        default_resolution="720p",
        default_aspect_ratio="16:9",
        audio_mode="optional",
        default_audio=False,
        supports_t2v=True,
        supports_i2v=True,
        supports_first_last=True,
        first_last_forces_duration=None,
        i2v_model_id=None,
        accepts_local_image=True,
        forces_max_duration_at=(),
        forced_duration_value=None,
        fps_options=(),
        default_fps=None,
        supports_negative_prompt=True,
        typical_wait="~30 seconds",
        notes="Deterministic provider, no cost or network, completes in ~30s (simulates long queues).",
        deprecated_on=None,
    ),
    "mock-fail": VideoModelSpec(
        provider="mock",
        model_id="mock-fail",
        label="Mock (fail)",
        durations=(4, 6, 8),
        duration_range=None,
        resolutions=("720p",),
        aspect_ratios=("16:9",),
        default_duration=4,
        default_resolution="720p",
        default_aspect_ratio="16:9",
        audio_mode="optional",
        default_audio=False,
        supports_t2v=True,
        supports_i2v=True,
        supports_first_last=True,
        first_last_forces_duration=None,
        i2v_model_id=None,
        accepts_local_image=True,
        forces_max_duration_at=(),
        forced_duration_value=None,
        fps_options=(),
        default_fps=None,
        supports_negative_prompt=True,
        typical_wait="~5 seconds (always fails)",
        notes="Deterministic provider that fails on purpose at ~5s, to test the error flow.",
        deprecated_on=None,
    ),
}

MOCK_PROVIDER_META: dict[str, Any] = {
    "label": "Mock",
    "default_model": "mock-fast",
    "key_env": "",
    "models": list(MOCK_MODELS),
    "notes": "Local deterministic provider to test the E2E flow without spending money or network.",
}

# Default global cuando no se indica provider.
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

    async def status(self, task: Any) -> StatusResult: ...

    async def result(self, task: Any, dest_dir: Path) -> ResultPayload: ...

    def estimate_cost(
        self, model: str, duration: int, resolution: str, audio: bool
    ) -> dict[str, Any]: ...


# --------------------------------------------------------------------------- #
# Resolucion de provider/modelo y normalizacion de parametros
# --------------------------------------------------------------------------- #


def resolve_provider_and_model(
    provider: str | None, model: str | None
) -> tuple[str, VideoModelSpec]:
    """Resuelve provider y modelo aplicando defaults, valida que existan.

    Si `provider` es None se usa el default global (`gemini`). Si `model` es
    None se usa el modelo por defecto del provider. Solo conoce los providers
    reales (gemini/fal/piapi); el provider "mock" se resuelve en
    app/services/video_service.py porque depende de settings.VIDEO_MOCK_ENABLED.
    """
    chosen_provider = (provider or DEFAULT_PROVIDER).strip().lower()
    if chosen_provider not in VIDEO_MODELS:
        raise RuntimeError(
            f"Unknown video provider: '{chosen_provider}'. "
            f"Use: {', '.join(VIDEO_MODELS)}"
        )

    models = VIDEO_MODELS[chosen_provider]
    chosen_model = model or VIDEO_PROVIDERS[chosen_provider]["default_model"]
    if chosen_model not in models:
        raise RuntimeError(
            f"Model '{chosen_model}' does not belong to provider '{chosen_provider}'. "
            f"Valid models: {', '.join(models)}"
        )

    return chosen_provider, models[chosen_model]


def _is_local_path(image_url: str) -> bool:
    """Distingue una ruta local de una URL publica o una data URI."""
    lowered = image_url.strip().lower()
    return not (
        lowered.startswith("http://")
        or lowered.startswith("https://")
        or lowered.startswith("data:")
    )


def _round_up_duration(spec: VideoModelSpec, duration: int, notes: list[str]) -> int:
    """Redondea `duration` hacia arriba al valor valido mas cercano (clamp a [min, max])."""
    if spec.durations is not None:
        valid = spec.durations
        if duration in valid:
            return duration
        candidates = [v for v in valid if v >= duration]
        new_duration = min(candidates) if candidates else max(valid)
        notes.append(
            f"Duration {duration}s is not supported by {spec.model_id}, adjusted to "
            f"{new_duration}s (valid values: {', '.join(str(v) for v in valid)})."
        )
        return new_duration

    if spec.duration_range is not None:
        lo, hi = spec.duration_range
        if lo <= duration <= hi:
            return duration
        new_duration = min(max(duration, lo), hi)
        notes.append(
            f"Duration {duration}s is out of range for {spec.model_id}, adjusted to "
            f"{new_duration}s (valid range: {lo}-{hi}s)."
        )
        return new_duration

    return duration  # no deberia alcanzarse: todo spec define uno de los dos


def normalize_params(
    spec: VideoModelSpec,
    duration: int | None,
    resolution: str | None,
    aspect_ratio: str | None,
    audio: bool | None,
    fps: int | None,
    image_url: str | None,
    mode: str = "t2v",
) -> tuple[dict[str, Any], list[str]]:
    """Normaliza los parametros de una peticion de video contra `spec`.

    Aplica, en orden: 1) defaults del spec, 2) validacion de resolucion,
    3) redondeo de duracion, 4) forzado de duracion en Veo para resoluciones
    altas, 4b) forzado de duracion en modo first_last (Veo fast/standard:
    8s), 5) fps/resolucion obligatorios en fal para duraciones largas,
    6) audio forzado si el modelo siempre lo genera, 7) validacion de i2v.

    Devuelve `(params, notes)`. Lanza RuntimeError si resolution es invalida o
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

    # 2. Resolucion invalida: error explicito (nunca se normaliza en silencio).
    if resolution not in spec.resolutions:
        raise RuntimeError(
            f"Resolution '{resolution}' is not valid for {spec.provider}/{spec.model_id}. "
            f"Valid: {', '.join(spec.resolutions)}"
        )

    # 3. Duracion invalida: redondeo hacia arriba, clamp, nota.
    duration = _round_up_duration(spec, duration, notes)

    # 4. Veo: ciertas resoluciones fuerzan una duracion determinada.
    if (
        resolution in spec.forces_max_duration_at
        and spec.forced_duration_value is not None
        and duration != spec.forced_duration_value
    ):
        notes.append(
            f"Resolution '{resolution}' on {spec.model_id} requires "
            f"{spec.forced_duration_value}s: duration {duration}s -> "
            f"{spec.forced_duration_value}s."
        )
        duration = spec.forced_duration_value

    # 4b. first_last: algunos modelos fuerzan una duracion fija (Veo fast/standard: 8s).
    if (
        mode == "first_last"
        and spec.first_last_forces_duration is not None
        and duration != spec.first_last_forces_duration
    ):
        notes.append(
            f"first_last mode on {spec.model_id} requires "
            f"{spec.first_last_forces_duration}s: duration {duration}s -> "
            f"{spec.first_last_forces_duration}s."
        )
        duration = spec.first_last_forces_duration

    # 5. fal: duraciones > 10s exigen fps=25 y resolution='1080p'.
    if spec.provider == "fal" and duration > 10:
        if fps != 25:
            notes.append(f"fal requires fps=25 for durations >10s: fps {fps} -> 25.")
            fps = 25
        if resolution != "1080p":
            notes.append(
                f"fal requires resolution='1080p' for durations >10s: "
                f"resolution '{resolution}' -> '1080p'."
            )
            resolution = "1080p"

    # 6. audio_mode == "always": forzado a True.
    if spec.audio_mode == "always" and audio is not True:
        notes.append(f"{spec.model_id} always generates audio: audio forced to True.")
        audio = True

    # 7. image_url presente: valida i2v y ruta local.
    if image_url:
        if not spec.supports_i2v:
            raise RuntimeError(
                f"{spec.provider}/{spec.model_id} does not support image-to-video (i2v)."
            )
        if _is_local_path(image_url) and not spec.accepts_local_image:
            raise RuntimeError(
                f"{spec.provider}/{spec.model_id} does not accept local paths in "
                f"image_url, use a public URL instead."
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
