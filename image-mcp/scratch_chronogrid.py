"""Assets de ChronoGrid (experimento fable-vs-opus): 20 imagenes Nano Banana Pro.

Prompts fuente: fable-vs-opus/docs/ASSET_PROMPTS.md. Adaptacion necesaria:
Gemini no genera canal alfa, asi que los assets "transparent background"
(tiles, orbs, trofeos, logo) se piden sobre negro puro #000000 y el pipeline
de optimizacion del contenedor extrae el alfa por luminancia.

Salida: output/chronogrid/<nombre>.png|jpg
"""

import asyncio

from image_mcp.providers import generate_gemini
from image_mcp.server import _save_image, _log_generation
from image_mcp.pricing import estimate_cost
from image_mcp.config import config

MODEL = "gemini-3-pro-image-preview"
OUT = "chronogrid"

# Coletilla para piezas de UI que necesitan alfa (se extrae en postproceso)
ISOLATED = (
    " Single object perfectly centered, isolated on a solid pure black background "
    "(#000000), no other elements, no floor, no reflections outside the object, no text."
)

# (nombre, aspect_ratio, image_size, prompt)
ASSETS = [
    ("logo", "1:1", "1K",
     "Premium modern game logo for a puzzle game called ChronoGrid. Flat vector style. "
     "Blue and purple neon palette. Minimal. No text except the word ChronoGrid. "
     "Professional mobile game quality." + ISOLATED),
    ("hero-bg", "16:9", "2K",
     "A futuristic floating city made of glowing cubes suspended in space. Clean geometry. "
     "Soft volumetric lighting. Blue, cyan and purple. No characters. No text. Digital art. "
     "Ultra high detail."),
    ("board-bg", "1:1", "2K",
     "Top-down futuristic puzzle board. Square grid glowing floor, clean orthogonal "
     "geometry. Dark metallic materials. Subtle blue neon. Designed to place UI on top. "
     "No pieces. No text."),
    ("tile-base", "1:1", "1K",
     "Premium puzzle tile for a futuristic game. Rounded corners. Dark glass. Blue neon "
     "borders. Empty center. Professional mobile game asset." + ISOLATED),
    ("tile-locked", "1:1", "1K",
     "Futuristic locked puzzle tile. Dark titanium. Blue glowing lock icon in the center. "
     "Rounded corners. Premium mobile game asset." + ISOLATED),
    ("tile-selected", "1:1", "1K",
     "Premium selected puzzle tile for a futuristic game. Rounded corners. Dark glass with "
     "bright cyan glow along the borders. Empty center. Ready for UI integration." + ISOLATED),
    ("tile-wrong", "1:1", "1K",
     "Premium error puzzle tile for a futuristic game. Rounded corners. Dark glass with red "
     "neon glowing borders. Empty center. Futuristic." + ISOLATED),
    ("tile-success", "1:1", "1K",
     "Premium futuristic success puzzle tile. Rounded corners. Dark glass with green neon "
     "glowing borders and soft glow. Empty center." + ISOLATED),
    ("orb-blue", "1:1", "1K",
     "An energy orb. Blue plasma sphere. Game asset. Ultra clean." + ISOLATED),
    ("orb-purple", "1:1", "1K",
     "Purple plasma energy orb sphere. Premium mobile game asset." + ISOLATED),
    ("orb-orange", "1:1", "1K",
     "Orange plasma energy orb sphere. High detail. Premium game asset." + ISOLATED),
    ("orb-green", "1:1", "1K",
     "Green plasma energy orb sphere. Stylized. Premium quality game asset." + ISOLATED),
    ("orb-white", "1:1", "1K",
     "White glowing plasma energy orb sphere. Futuristic. Premium game asset." + ISOLATED),
    ("victory", "16:9", "2K",
     "A futuristic puzzle room opening after solving the final challenge. Blue light. Epic. "
     "No characters. No text. Ultra detailed."),
    ("game-over", "16:9", "2K",
     "A futuristic room collapsing into darkness after a failed puzzle. Blue and red "
     "lighting. No characters. No text."),
    ("trophy-bronze", "1:1", "1K",
     "Bronze futuristic achievement badge, hexagonal medal with glowing bronze accents. "
     "Premium game asset." + ISOLATED),
    ("trophy-silver", "1:1", "1K",
     "Silver futuristic achievement badge, hexagonal medal with glowing silver accents. "
     "Premium game asset." + ISOLATED),
    ("trophy-gold", "1:1", "1K",
     "Gold futuristic achievement badge, hexagonal medal with glowing gold accents. "
     "Premium game asset." + ISOLATED),
    ("settings-bg", "16:9", "2K",
     "Minimal futuristic control room. Soft neon. Blurred enough to place menus on top. "
     "No characters. No text."),
    ("loading", "16:9", "2K",
     "Minimal futuristic loading illustration. Floating glowing cubes. Blue palette. "
     "No characters. No text."),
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
                path = _save_image(res.image_data, res.image_format, name, f"{OUT}/{name}")
                _log_generation(
                    path, kind="generate", prompt=prompt, provider="gemini", model=MODEL,
                    params={"aspect_ratio": ratio, "image_size": size}, meta=res.meta, cost=cost,
                )
                return f"OK  {name} -> {path}  (~${cost.get('cost_usd')})"
            except Exception as e:  # noqa: BLE001 - reintento unico y reporte
                last_err = e
                await asyncio.sleep(3)
        return f"FAIL {name}: {last_err}"


async def main() -> None:
    (config.OUTPUT_DIR / OUT).mkdir(parents=True, exist_ok=True)
    results = await asyncio.gather(*(one(*a) for a in ASSETS))
    fails = [r for r in results if r.startswith("FAIL")]
    for r in results:
        print(r)
    print(f"\n{len(results) - len(fails)}/{len(results)} generados")


if __name__ == "__main__":
    asyncio.run(main())
