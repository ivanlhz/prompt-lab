"""CLI de desarrollo para probar el flujo de vídeo sin hablar el protocolo MCP.

Invoca las implementaciones puras de image_mcp/video_tools.py desde PowerShell:

    uv run --native-tls python tests/video_cli.py models
    uv run --native-tls python tests/video_cli.py submit --provider gemini --prompt "..." --duration 5
    uv run --native-tls python tests/video_cli.py status vid_20260731-153012_a1b2c3
    uv run --native-tls python tests/video_cli.py tasks

Es una herramienta de integración manual (gasta dinero real al hacer submit);
los tests automáticos viven en los test_*.py de este directorio.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

# Ejecutable también sin instalar el paquete (uv run python tests/video_cli.py).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from image_mcp.video_tools import (  # noqa: E402
    _video_generate_impl,
    _video_list_models_impl,
    _video_list_tasks_impl,
    _video_status_impl,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="CLI de integración de vídeo (image-mcp)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("models", help="Lista modelos con precios")

    p_submit = sub.add_parser("submit", help="Lanza una generación (gasta dinero)")
    p_submit.add_argument("--prompt", required=True)
    p_submit.add_argument("--provider", default=None, choices=["gemini", "fal", "piapi"])
    p_submit.add_argument("--model", default=None)
    p_submit.add_argument("--duration", type=int, default=None)
    p_submit.add_argument("--resolution", default=None)
    p_submit.add_argument("--aspect-ratio", dest="aspect_ratio", default=None)
    p_submit.add_argument("--audio", default=None, choices=["on", "off"])
    p_submit.add_argument("--image-url", dest="image_url", default=None)
    p_submit.add_argument("--max-cost", dest="max_cost", type=float, default=None)
    p_submit.add_argument("--filename", default=None)

    p_status = sub.add_parser("status", help="Consulta un task (descarga si está listo)")
    p_status.add_argument("task_id")
    p_status.add_argument("--no-download", action="store_true")

    p_tasks = sub.add_parser("tasks", help="Lista tasks registrados")
    p_tasks.add_argument("--limit", type=int, default=10)
    p_tasks.add_argument("--status", default=None)

    args = parser.parse_args()

    try:
        if args.cmd == "models":
            print(_video_list_models_impl())
        elif args.cmd == "submit":
            audio = None if args.audio is None else (args.audio == "on")
            out = asyncio.run(
                _video_generate_impl(
                    prompt=args.prompt,
                    provider=args.provider,
                    model=args.model,
                    image_url=args.image_url,
                    duration=args.duration,
                    resolution=args.resolution,
                    aspect_ratio=args.aspect_ratio,
                    audio=audio,
                    max_cost=args.max_cost,
                    filename=args.filename,
                )
            )
            print(out)
        elif args.cmd == "status":
            print(asyncio.run(_video_status_impl(args.task_id, download=not args.no_download)))
        elif args.cmd == "tasks":
            print(_video_list_tasks_impl(limit=args.limit, status=args.status))
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
