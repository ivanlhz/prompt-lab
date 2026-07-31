"""Imagenes conceptuales para el hilo de Threads: tutorial "acceso de agentes de IA
sin perder el control" (7 posts, cuenta @ivanlopezdev, programado via threadsnomy).

Nano Banana Pro (gemini-3-pro-image-preview). Editorial, NO infografia/slide.
Serie coherente: near-black, un unico acento verde lima acido (#c6f24e), 4:5.
"""

import asyncio

from image_mcp.providers import generate_gemini
from image_mcp.server import _save_image, _log_generation
from image_mcp.pricing import estimate_cost
from image_mcp.config import config

MODEL = "gemini-3-pro-image-preview"
SERIES = "threads-mcp-tutorial"

STYLE = (
    "Editorial conceptual photograph-illustration, cinematic, premium, moody, NOT a UI "
    "infographic slide, NOT a diagram. Deep near-black background, near-monochrome dark "
    "palette with a SINGLE acid lime-green accent color (#c6f24e) as the only vivid color. "
    "Strong directional studio lighting, shallow depth of field, lots of negative space. "
    "Vertical composition. "
)

CONCEPTS = [
    (
        "01-portada-llave-pregunta",
        STYLE
        + "A single massive vault door slightly ajar in darkness, and in front of it a small "
        "glowing keyhole shaped exactly like a question mark, radiating acid lime-green "
        "light. A faint humanoid silhouette of soft light waits at a respectful distance. "
        "Tension between power and permission. One short bold clean sans-serif line near the "
        "bottom reads exactly: '¿CON QUÉ PERMISOS?'. Spelling must be exact.",
    ),
    (
        "02-llaves-por-niveles",
        STYLE
        + "Dramatic still life on dark textured stone: three physical keys floating in a row, "
        "each one visibly more intricate and heavier than the previous, from a tiny simple "
        "key to a complex master key. Only the teeth of the keys glow acid lime-green, "
        "brighter with each level. Small engraved metal tags hang from them reading exactly: "
        "'LEER', 'PROGRAMAR', 'PUBLICAR'. Spelling must be exact. No other text.",
    ),
    (
        "03-consentimiento",
        STYLE
        + "A human hand emerging from darkness about to press one of two large physical "
        "brushed-metal buttons on a pedestal: the left button is unlit dark glass, the right "
        "one glows warm acid lime-green. Above them floats a translucent glass card with a "
        "clean permissions list etched into it, unreadable small text. Cinematic tension of "
        "an explicit choice. One short bold sans-serif caption at the bottom reads exactly: "
        "'AUTORIZAR O DENEGAR'. Spelling must be exact.",
    ),
    (
        "04-credenciales-caducan",
        STYLE
        + "A physical brass key inside a large elegant hourglass, the key slowly dissolving "
        "into fine luminous sand that falls to the bottom chamber. The falling sand grains "
        "glow acid lime-green like tiny pixels. Concept: access that expires by design. One "
        "short bold sans-serif caption at the bottom reads exactly: 'EL ACCESO CADUCA'. "
        "Spelling must be exact.",
    ),
    (
        "05-nunca-toca-la-base",
        STYLE
        + "A sleek robotic hand on the left reaches toward a monolithic dark server vault, "
        "but is separated from it by a thick pristine glass wall. In the glass there is a "
        "single small service window, a narrow illuminated slot glowing acid lime-green, "
        "through which a single glowing envelope-sized request passes. The machine never "
        "touches the vault directly. One short bold sans-serif caption at the bottom reads "
        "exactly: 'NUNCA TOCA LA BASE DE DATOS'. Spelling must be exact.",
    ),
    (
        "06-limites-trazabilidad",
        STYLE
        + "A dark polished floor in fog where a trail of glowing acid lime-green footprints "
        "walks toward a tall elegant turnstile gate with a small analog counter mechanism. "
        "Each footprint leaves a visible luminous imprint that stays lit. Concept: every "
        "action leaves a trace and passes a limit. One short bold sans-serif caption at the "
        "bottom reads exactly: 'TODO DEJA HUELLA'. Spelling must be exact.",
    ),
    (
        "07-cierre-control-permite",
        STYLE
        + "A human hand calmly releasing a small bird made of glowing acid lime-green light "
        "into dark open space; a single ultra-fine luminous thread connects the bird back to "
        "the hand, elegant and taut, clearly a tether not a cage. Freedom enabled by "
        "control. One short bold sans-serif caption at the bottom reads exactly: 'EL CONTROL "
        "NO FRENA. PERMITE.'. Spelling must be exact.",
    ),
]


async def one(name: str, prompt: str) -> str:
    res = await generate_gemini(
        prompt=prompt,
        model=MODEL,
        aspect_ratio="4:5",
        image_size="2K",
    )
    cost = estimate_cost("gemini", MODEL, res.meta)
    path = _save_image(res.image_data, res.image_format, name, f"{SERIES}/{name}")
    _log_generation(
        path, kind="generate", prompt=prompt, provider="gemini", model=MODEL,
        params={"aspect_ratio": "4:5", "image_size": "2K"}, meta=res.meta, cost=cost,
    )
    return f"{name} -> {path}  (coste~${cost.get('cost_usd')})"


async def main() -> None:
    (config.OUTPUT_DIR / SERIES).mkdir(parents=True, exist_ok=True)
    results = await asyncio.gather(*(one(n, p) for n, p in CONCEPTS))
    for r in results:
        print(r)


if __name__ == "__main__":
    asyncio.run(main())
