"""Genera un carrusel de 5 slides sobre 'Agentic OS' para Threads usando el MCP."""

import asyncio

from image_mcp.providers import generate_gemini

# Sistema de diseño compartido por TODAS las slides -> consistencia de serie.
STYLE = (
    "Vertical social media carousel slide for Threads, 4:5 editorial tech design. "
    "Deep charcoal near-black background (#0d0f12) with a very subtle dark dot grid, "
    "one single glowing emerald-teal accent color (#2dd4bf), clean bold geometric "
    "sans-serif typography, generous negative space, minimalist premium tech look, "
    "consistent design system across the series, thin corner UI ticks, tiny '@' handle "
    "footer. Crisp, high contrast, professional, no photo, flat vector/graphic style. "
    "Spelling MUST be exact. Text in Spanish. "
)

SLIDES = [
    (
        "slide-1-portada",
        STYLE
        + "SLIDE 1 of 5, the COVER. A huge two-line title reading exactly 'AGENTIC' on the "
        "first line and 'OS' on the second line in massive white letters, the word 'OS' "
        "highlighted in emerald-teal. Small kicker above reading 'HILO / GUIA'. A small "
        "subtitle below reading 'El sistema operativo de los agentes de IA'. Bottom-right "
        "a small '1/5' page indicator. Center a minimal glowing hexagon/chip icon.",
    ),
    (
        "slide-2-que-es",
        STYLE
        + "SLIDE 2 of 5. Top label 'QUE ES' in emerald-teal. Big headline reading exactly "
        "'Un entorno donde la IA no solo responde: actua'. Below, a short paragraph reading "
        "'Un Agentic OS coordina agentes que planifican, deciden y ejecutan tareas por ti, "
        "con acceso a tus herramientas y datos.' Bottom-right '2/5'.",
    ),
    (
        "slide-3-como-funciona",
        STYLE
        + "SLIDE 3 of 5. Top label 'COMO FUNCIONA' in emerald-teal. Headline 'El bucle "
        "agentico'. A clean circular loop diagram with 4 connected nodes with arrows, each "
        "node labeled exactly: 'PERCIBIR', 'RAZONAR', 'ACTUAR', 'APRENDER', arrows forming a "
        "cycle, emerald-teal glowing connectors. Bottom-right '3/5'.",
    ),
    (
        "slide-4-piezas",
        STYLE
        + "SLIDE 4 of 5. Top label 'PIEZAS CLAVE' in emerald-teal. Headline 'De que esta "
        "hecho'. A clean 2x2 grid of four cards, each with a small line icon and a label, "
        "labeled exactly: 'MEMORIA', 'HERRAMIENTAS (MCP)', 'ORQUESTACION', 'AUTONOMIA'. "
        "Bottom-right '4/5'.",
    ),
    (
        "slide-5-cierre",
        STYLE
        + "SLIDE 5 of 5, the CLOSING slide. A big bold statement reading exactly 'El futuro "
        "no se usa. Se delega.' Below, smaller text 'Guarda este hilo y sigueme para mas "
        "sobre IA y agentes.' A minimal emerald-teal arrow or bookmark icon and a 'SEGUIR' "
        "pill button. Bottom-right '5/5'.",
    ),
]


async def one(name: str, prompt: str) -> str:
    res = await generate_gemini(
        prompt=prompt,
        model="gemini-2.5-flash-image",
        aspect_ratio="4:5",
        image_size="2K",
    )
    from image_mcp.server import _save_image

    path = _save_image(res.image_data, res.image_format, name, f"carousel/{name}")
    return f"{name} -> {path}"


async def main() -> None:
    from image_mcp.config import config

    (config.OUTPUT_DIR / "carousel").mkdir(parents=True, exist_ok=True)
    results = await asyncio.gather(*(one(n, p) for n, p in SLIDES))
    for r in results:
        print(r)


if __name__ == "__main__":
    asyncio.run(main())
