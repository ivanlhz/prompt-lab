"""Servidor MCP de creación de imágenes para Claude Code.

Expone herramientas para generar y editar imágenes con Gemini (Nano Banana)
y OpenAI (gpt-image). Guarda cada imagen en disco y devuelve la ruta absoluta
para que Claude Code pueda abrirla con Read.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from image_mcp.config import config
from image_mcp.pricing import estimate_cost
from image_mcp.providers import (
    PROVIDERS,
    generate_gemini,
    generate_openai,
)
from image_mcp.video_tools import register_video_tools

mcp = FastMCP("image-mcp")
register_video_tools(mcp)


def _slugify(text: str, max_len: int = 40) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
    return (slug[:max_len].strip("-")) or "image"


def _timestamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def _save_image(data: bytes, image_format: str, prompt: str, filename: str | None) -> Path:
    out_dir = config.OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    ext = "jpg" if image_format in ("jpg", "jpeg") else image_format
    if filename:
        name = filename if filename.lower().endswith(f".{ext}") else f"{filename}.{ext}"
    else:
        name = f"{_timestamp()}-{_slugify(prompt)}.{ext}"
    path = out_dir / name
    # Evita sobrescribir.
    if path.exists() and not filename:
        path = out_dir / f"{path.stem}-{_timestamp()}{path.suffix}"
    path.write_bytes(data)
    return path


def _log_generation(
    path: Path,
    kind: str,
    prompt: str,
    provider: str,
    model: str,
    params: dict[str, Any],
    meta: dict[str, Any],
    cost: dict[str, Any] | None = None,
    reference_images: list[str] | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Registra una generación: sidecar JSON junto al archivo + línea en generations.jsonl.

    `image_path` se escribe siempre (también para vídeo, con la ruta del MP4)
    por compatibilidad con list_generations y los sidecars antiguos;
    `media_path`/`media_type` son los campos nuevos agnósticos del tipo.
    Devuelve el registro escrito. Los fallos de logging nunca rompen la generación.
    """
    cost = cost or {}
    entry: dict[str, Any] = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "kind": kind,  # "generate" | "edit" | "video"
        "provider": provider,
        "model": model,
        "prompt": prompt,
        "params": {k: v for k, v in params.items() if v is not None},
        "reference_images": reference_images or [],
        "image_path": str(path),
        "image_filename": path.name,
        "media_path": str(path),
        "media_type": "video" if kind == "video" else "image",
        "cost_usd": cost.get("cost_usd"),
        "cost": cost,
        "meta": meta,
    }
    if extra:
        entry.update(extra)
    try:
        # Sidecar junto a la imagen: <imagen>.json
        sidecar = path.with_suffix(path.suffix + ".json")
        sidecar.write_text(
            json.dumps(entry, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )
        # Log central append-only.
        log_file = config.OUTPUT_DIR / "generations.jsonl"
        with log_file.open("a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
    except Exception as exc:  # pragma: no cover - logging best-effort
        entry["_log_error"] = str(exc)
    return entry


def _resolve_settings(
    provider: str,
    model: str | None,
    image_size: str | None,
    aspect_ratio: str | None,
    quality: str | None,
) -> tuple[str, str | None, str | None, str | None]:
    """Aplica los defaults recomendados del provider cuando el caller no los indica.

    - model     -> default_model (el MEJOR modelo, no el peor)
    - image_size-> default_image_size (alta resolución)
    - quality   -> default_quality (solo OpenAI, 'high')
    - aspect_ratio se respeta tal cual; solo se rellena si el provider define uno.
    """
    info = PROVIDERS[provider]
    chosen_model = model or info["default_model"]
    chosen_size = image_size if image_size is not None else info.get("default_image_size")
    chosen_ar = aspect_ratio if aspect_ratio is not None else info.get("default_aspect_ratio")
    chosen_quality = quality if quality is not None else info.get("default_quality")
    return chosen_model, chosen_size, chosen_ar, chosen_quality


def _resolve_refs(image_paths: list[str] | None) -> list[Path] | None:
    if not image_paths:
        return None
    resolved: list[Path] = []
    for raw in image_paths:
        p = Path(raw).expanduser()
        if not p.is_file():
            raise RuntimeError(f"Imagen de referencia no encontrada: {p}")
        resolved.append(p)
    return resolved


def _format_cost(cost: dict[str, Any]) -> str:
    c = cost.get("cost_usd")
    if c is None:
        return f"Coste: n/d ({cost.get('note', 'sin tarifa')})"
    est = " (estimado)" if cost.get("is_estimate") else ""
    tokens = cost.get("tokens", {})
    tok_str = ""
    if tokens:
        tok_str = (
            f" [tokens in/out: {tokens.get('text_input', 0) + tokens.get('image_input', 0)}"
            f"/{tokens.get('image_output', 0)}]"
        )
    return f"Coste{est}: ${c:.4f} USD{tok_str}"


def _format_result(path: Path, meta: dict[str, Any], cost: dict[str, Any]) -> str:
    sidecar = path.with_suffix(path.suffix + ".json")
    log_file = config.OUTPUT_DIR / "generations.jsonl"
    return (
        f"✅ Imagen generada correctamente.\n\n"
        f"Ruta: {path}\n"
        f"Provider: {meta.get('provider')}\n"
        f"Modelo: {meta.get('model')}\n"
        f"{_format_cost(cost)}\n"
        f"Metadatos: {json.dumps(meta, ensure_ascii=False, default=str)}\n"
        f"Registro (prompt + parámetros): {sidecar}\n"
        f"Log central: {log_file}\n\n"
        f"Puedes abrirla con la herramienta Read sobre la ruta anterior."
    )


@mcp.tool()
def list_image_providers() -> str:
    """Lista los providers de imagen disponibles, sus modelos, si soportan edición
    y qué parámetros aceptan. Úsalo para saber qué generar y con qué modelo."""
    lines = ["Providers de imagen disponibles:\n"]
    for name, info in PROVIDERS.items():
        key_ok = bool(
            config.GEMINI_API_KEY if name == "gemini" else config.OPENAI_API_KEY
        )
        estado = "✅ clave configurada" if key_ok else "⚠️ falta la API key"
        lines.append(f"### {name}  ({estado})")
        lines.append(f"- Modelo recomendado (default): {info['default_model']}")
        lines.append(f"- Modelos (mejor→peor): {', '.join(info['models'])}")
        defaults = (
            f"image_size={info.get('default_image_size')}, "
            f"aspect_ratio={info.get('default_aspect_ratio')}"
        )
        if info.get("default_quality"):
            defaults += f", quality={info.get('default_quality')}"
        lines.append(f"- Defaults: {defaults}")
        lines.append(f"- Edición con imágenes de referencia: {'sí' if info['supports_edit'] else 'no'}")
        lines.append(f"- Parámetros: {', '.join(info['params'])}")
        lines.append(f"- Notas: {info['notes']}\n")
    lines.append(f"Directorio de salida: {config.OUTPUT_DIR}")
    return "\n".join(lines)


@mcp.tool()
async def generate_image(
    prompt: str,
    provider: str = "gemini",
    model: str | None = None,
    aspect_ratio: str | None = None,
    image_size: str | None = None,
    quality: str | None = None,
    background: str | None = None,
    output_format: str | None = None,
    temperature: float | None = None,
    filename: str | None = None,
) -> str:
    """Genera una imagen a partir de un prompt de texto (text-to-image).

    RECOMENDACIÓN DE MODELO (elige siempre a conciencia, no el más barato):
    - gemini: 'gemini-3-pro-image-preview' (default, MEJOR calidad y texto),
      'gemini-3-pro-image' (Pro estable), 'gemini-nano-banana-2.1' (Nano Banana 2.1, barato),
      'gemini-3.1-flash-image-preview' (equilibrio), 'gemini-2.5-flash-image' (rápido/barato).
    - openai: 'gpt-image-2' (default, recomendado), 'gpt-image-1'.
    Si NO especificas model/image_size/quality se usan los defaults de MÁXIMA calidad.

    Args:
        prompt: Descripción detallada de la imagen a crear.
        provider: 'gemini' (Nano Banana) o 'openai' (gpt-image). Por defecto 'gemini'.
        model: Modelo concreto. Si se omite -> modelo recomendado (el mejor) del provider.
        aspect_ratio: '1:1' (default gemini), '4:5', '16:9', '9:16' (vertical)... Especifícalo
            según el destino (p.ej. '4:5' o '9:16' para redes sociales).
        image_size: gemini '1K'/'2K'/'4K' (default '2K'); openai
            '1024x1024'/'1536x1024'/'1024x1536'/'auto' (default '1024x1024').
            gpt-image-2 acepta además cualquier 'ANCHOxALTO' con lados múltiplos
            de 16 y aspecto entre 1:3 y 3:1, p.ej. '2048x2560' (4:5).
        quality: solo OpenAI: 'low'|'medium'|'high'|'auto' (default 'high').
        background: solo OpenAI: 'transparent'|'opaque'|'auto'.
        output_format: solo OpenAI: 'png'|'jpeg'|'webp'.
        temperature: solo Gemini: 0.0–1.0.
        filename: nombre de archivo opcional (sin ruta). Si se omite se genera uno.

    Devuelve la ruta absoluta del archivo guardado y metadatos.
    """
    provider = provider.strip().lower()
    if provider not in PROVIDERS:
        raise RuntimeError(f"Provider desconocido: {provider}. Usa: {', '.join(PROVIDERS)}")
    if model and model not in PROVIDERS[provider]["models"]:
        raise RuntimeError(
            f"Modelo '{model}' no válido para {provider}. "
            f"Modelos: {', '.join(PROVIDERS[provider]['models'])}"
        )
    chosen_model, image_size, aspect_ratio, quality = _resolve_settings(
        provider, model, image_size, aspect_ratio, quality
    )

    if provider == "gemini":
        result = await generate_gemini(
            prompt=prompt,
            model=chosen_model,
            aspect_ratio=aspect_ratio,
            image_size=image_size,
            temperature=temperature,
        )
    else:
        result = await generate_openai(
            prompt=prompt,
            model=chosen_model,
            aspect_ratio=aspect_ratio,
            image_size=image_size,
            quality=quality,
            background=background,
            output_format=output_format,
        )

    cost = estimate_cost(provider, chosen_model, result.meta)
    path = _save_image(result.image_data, result.image_format, prompt, filename)
    _log_generation(
        path,
        kind="generate",
        prompt=prompt,
        provider=provider,
        model=chosen_model,
        params={
            "aspect_ratio": aspect_ratio,
            "image_size": image_size,
            "quality": quality,
            "background": background,
            "output_format": output_format,
            "temperature": temperature,
        },
        meta=result.meta,
        cost=cost,
    )
    return _format_result(path, result.meta, cost)


@mcp.tool()
async def edit_image(
    prompt: str,
    image_paths: list[str],
    provider: str = "gemini",
    model: str | None = None,
    aspect_ratio: str | None = None,
    image_size: str | None = None,
    quality: str | None = None,
    background: str | None = None,
    output_format: str | None = None,
    temperature: float | None = None,
    filename: str | None = None,
) -> str:
    """Edita/transforma una o varias imágenes de referencia siguiendo un prompt.

    Args:
        prompt: Instrucción de edición o transformación.
        image_paths: Lista de rutas locales a las imágenes de referencia (1 o más).
        provider: 'gemini' o 'openai'.
        (resto de args igual que generate_image)

    Devuelve la ruta absoluta del archivo guardado y metadatos.
    """
    provider = provider.strip().lower()
    if provider not in PROVIDERS:
        raise RuntimeError(f"Provider desconocido: {provider}. Usa: {', '.join(PROVIDERS)}")
    if model and model not in PROVIDERS[provider]["models"]:
        raise RuntimeError(
            f"Modelo '{model}' no válido para {provider}. "
            f"Modelos: {', '.join(PROVIDERS[provider]['models'])}"
        )
    refs = _resolve_refs(image_paths)
    if not refs:
        raise RuntimeError("Debes proporcionar al menos una imagen de referencia.")
    chosen_model, image_size, aspect_ratio, quality = _resolve_settings(
        provider, model, image_size, aspect_ratio, quality
    )

    if provider == "gemini":
        result = await generate_gemini(
            prompt=prompt,
            model=chosen_model,
            image_paths=refs,
            aspect_ratio=aspect_ratio,
            image_size=image_size,
            temperature=temperature,
        )
    else:
        result = await generate_openai(
            prompt=prompt,
            model=chosen_model,
            image_paths=refs,
            aspect_ratio=aspect_ratio,
            image_size=image_size,
            quality=quality,
            background=background,
            output_format=output_format,
        )

    cost = estimate_cost(provider, chosen_model, result.meta)
    path = _save_image(result.image_data, result.image_format, prompt, filename)
    _log_generation(
        path,
        kind="edit",
        prompt=prompt,
        provider=provider,
        model=chosen_model,
        params={
            "aspect_ratio": aspect_ratio,
            "image_size": image_size,
            "quality": quality,
            "background": background,
            "output_format": output_format,
            "temperature": temperature,
        },
        meta=result.meta,
        cost=cost,
        reference_images=[str(p) for p in refs],
    )
    return _format_result(path, result.meta, cost)


@mcp.tool()
def list_generations(limit: int = 10) -> str:
    """Muestra el historial de imágenes generadas (prompt, provider, modelo, ruta).

    Lee output/generations.jsonl. `limit` = nº de entradas más recientes (0 = todas).
    """
    log_file = config.OUTPUT_DIR / "generations.jsonl"
    if not log_file.is_file():
        return f"No hay generaciones registradas todavía. (Log esperado en {log_file})"

    lines = [ln for ln in log_file.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if limit and limit > 0:
        lines = lines[-limit:]

    entries = []
    for ln in lines:
        try:
            entries.append(json.loads(ln))
        except Exception:
            continue

    total_cost = sum(float(e.get("cost_usd") or 0) for e in entries)
    out = [
        f"Historial de generaciones ({len(entries)} entradas, log: {log_file}).",
        f"Coste total (estimado) de las mostradas: ${total_cost:.4f} USD\n",
    ]
    for e in entries:
        prompt = e.get("prompt", "")
        prompt_short = (prompt[:120] + "…") if len(prompt) > 120 else prompt
        c = e.get("cost_usd")
        cost_str = f"${float(c):.4f}" if c is not None else "n/d"
        icon = "🎬 " if e.get("kind") == "video" else ""
        dur = e.get("duration_seconds") or (e.get("params") or {}).get("duration")
        dur_str = f" {dur}s" if e.get("kind") == "video" and dur else ""
        out.append(
            f"• {icon}[{e.get('timestamp')}] {e.get('provider')}/{e.get('model')} "
            f"({e.get('kind')}{dur_str}), coste≈{cost_str}\n"
            f"  Ruta: {e.get('media_path') or e.get('image_path')}\n"
            f"  Params: {json.dumps(e.get('params', {}), ensure_ascii=False)}\n"
            f"  Prompt: {prompt_short}\n"
        )
    return "\n".join(out)


def main() -> None:
    """Punto de entrada: arranca el servidor MCP sobre stdio."""
    mcp.run()


if __name__ == "__main__":
    main()
