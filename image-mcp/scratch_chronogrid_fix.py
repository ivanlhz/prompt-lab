"""Regeneracion de piezas de ChronoGrid que salieron mal en el primer batch.

Fallo del batch 1: el modelo ignoro el fondo negro en las 12 piezas de UI
(salieron sobre blanco, y tile-base ademas hexagonal y con checkerboard
pintado). Correccion: el fondo negro va como PRIMERA frase del prompt, se
prohibe explicitamente el blanco/checkerboard y se evita la palabra
"transparent". settings-bg se regenera en oscuro (salio blanco pastel y el
juego es dark por defecto).

El logo NO se regenera: se sustituye por un SVG artesanal en el contenedor.
"""

import asyncio

from image_mcp.providers import generate_gemini
from image_mcp.server import _save_image, _log_generation
from image_mcp.pricing import estimate_cost
from image_mcp.config import config

MODEL = "gemini-3-pro-image-preview"
OUT = "chronogrid"

DARK = (
    "The entire background is completely uniform pure black (#000000), edge to edge, "
    "dark moody scene. Absolutely no white, no light gray, no checkerboard pattern, "
    "no bright background, no drop shadow on white. "
)
TAIL = (
    " Single object perfectly centered, straight-on flat view, no perspective tilt, "
    "no other elements, no floor, no text, no watermark. Dark futuristic videogame "
    "UI asset with neon glow against the black."
)

ASSETS = [
    ("tile-base", "1:1", "1K",
     DARK + "A puzzle tile: perfect axis-aligned rounded SQUARE (not hexagonal), dark "
     "smoked glass surface with glowing blue neon border lines along its rounded square "
     "edge. Empty dark glass center." + TAIL),
    ("tile-locked", "1:1", "1K",
     DARK + "A locked puzzle tile: perfect axis-aligned rounded SQUARE of dark titanium "
     "metal with a small glowing blue padlock icon in the center." + TAIL),
    ("tile-selected", "1:1", "1K",
     DARK + "A selected puzzle tile: perfect axis-aligned rounded SQUARE of dark smoked "
     "glass with a bright cyan neon glowing border, stronger glow than normal." + TAIL),
    ("tile-wrong", "1:1", "1K",
     DARK + "An error puzzle tile: perfect axis-aligned rounded SQUARE of dark smoked "
     "glass with a red neon glowing border." + TAIL),
    ("tile-success", "1:1", "1K",
     DARK + "A success puzzle tile: perfect axis-aligned rounded SQUARE of dark smoked "
     "glass with a green neon glowing border and soft green glow." + TAIL),
    ("orb-blue", "1:1", "1K",
     DARK + "A glowing blue plasma energy orb, a sphere of electric blue plasma with "
     "lightning filaments inside, glowing brightly against the black." + TAIL),
    ("orb-purple", "1:1", "1K",
     DARK + "A glowing purple plasma energy orb, a sphere of violet plasma with "
     "lightning filaments inside, glowing brightly against the black." + TAIL),
    ("orb-orange", "1:1", "1K",
     DARK + "A glowing orange plasma energy orb, a sphere of fiery orange plasma with "
     "lightning filaments inside, glowing brightly against the black." + TAIL),
    ("orb-green", "1:1", "1K",
     DARK + "A glowing green plasma energy orb, a sphere of emerald green plasma with "
     "lightning filaments inside, glowing brightly against the black." + TAIL),
    ("orb-white", "1:1", "1K",
     DARK + "A glowing white plasma energy orb, a sphere of bright white-silver plasma "
     "with lightning filaments inside, glowing intensely against the black." + TAIL),
    ("trophy-bronze", "1:1", "1K",
     DARK + "A bronze futuristic achievement badge: hexagonal medal of dark bronze metal "
     "with glowing warm bronze circuit engravings." + TAIL),
    ("trophy-silver", "1:1", "1K",
     DARK + "A silver futuristic achievement badge: hexagonal medal of dark silver metal "
     "with glowing cool silver circuit engravings." + TAIL),
    ("trophy-gold", "1:1", "1K",
     DARK + "A gold futuristic achievement badge: hexagonal medal of dark gold metal "
     "with glowing warm golden circuit engravings." + TAIL),
    ("settings-bg", "16:9", "2K",
     "Minimal dark futuristic control room interior, deep navy and black tones "
     "(#0B1020), soft blue and purple neon accent lights, heavily blurred with depth "
     "of field, dark enough to place bright UI menus on top. No characters. No text."),
]

SEM = asyncio.Semaphore(4)


async def one(name: str, ratio: str, size: str, prompt: str) -> str:
    async with SEM:
        last_err: Exception | None = None
        for attempt in range(2):
            try:
                res = await generate_gemini(
                    prompt=prompt, model=MODEL, aspect_ratio=ratio, image_size=size,
                )
                cost = estimate_cost("gemini", MODEL, res.meta)
                path = _save_image(res.image_data, res.image_format, name, f"{OUT}/{name}-v2")
                _log_generation(
                    path, kind="generate", prompt=prompt, provider="gemini", model=MODEL,
                    params={"aspect_ratio": ratio, "image_size": size}, meta=res.meta, cost=cost,
                )
                return f"OK  {name} -> {path}  (~${cost.get('cost_usd')})"
            except Exception as e:  # noqa: BLE001
                last_err = e
                await asyncio.sleep(3)
        return f"FAIL {name}: {last_err}"


async def main() -> None:
    (config.OUTPUT_DIR / OUT).mkdir(parents=True, exist_ok=True)
    results = await asyncio.gather(*(one(*a) for a in ASSETS))
    fails = [r for r in results if r.startswith("FAIL")]
    for r in results:
        print(r)
    print(f"\n{len(results) - len(fails)}/{len(results)} regenerados")


if __name__ == "__main__":
    asyncio.run(main())
