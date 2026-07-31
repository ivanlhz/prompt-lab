"""Almacén de tasks de vídeo: un JSON por task en `config.VIDEO_TASKS_DIR`.

Un JSONL append-only obligaría a releer y reproducir todo el fichero para mutar
un estado; aquí cada task vive en su propio fichero (`<task_id>.json`) con
escritura atómica (`.tmp` + `os.replace`), lo que da lectura y mutación O(1)
por id sin un segundo índice que mantener sincronizado.
"""

from __future__ import annotations

import json
import os
import secrets
from dataclasses import asdict, dataclass, fields
from datetime import datetime
from pathlib import Path
from typing import Any

from image_mcp.config import config


@dataclass
class VideoTask:
    schema_version: int
    task_id: str
    provider: str  # "gemini" | "fal" | "piapi"
    model: str
    status: str  # "queued" | "running" | "completed" | "failed" | "expired"
    prompt: str
    params: dict[str, Any]  # duration, resolution, aspect_ratio, audio, fps, ...
    normalization_notes: list[str]
    native: dict[str, Any]  # gemini: operation_name; fal: request_id/status_url/response_url; piapi: task_id
    cost_estimate: dict[str, Any]  # salida de estimate_video_cost
    cost_actual: dict[str, Any] | None  # {cost_usd, is_estimate, source}
    created_at: str
    updated_at: str
    completed_at: str | None
    expires_at_hint: str | None  # gemini +2d, fal +7d, piapi +3d (asumido)
    video_url: str | None
    video_path: str | None
    error: str | None
    poll_count: int
    raw_last_status: dict[str, Any] | None  # última respuesta cruda, recortada


_FIELD_NAMES = {f.name for f in fields(VideoTask)}


def new_task_id() -> str:
    """Genera un id propio del MCP: `vid_<YYYYMMDD-HHMMSS>_<6 hex>`.

    Los ids nativos son heterogéneos (p.ej. el `operation.name` de Gemini lleva
    barras y no vale como nombre de fichero), así que el MCP necesita el suyo.
    """
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return f"vid_{timestamp}_{secrets.token_hex(3)}"


def _task_path(task_id: str) -> Path:
    return config.VIDEO_TASKS_DIR / f"{task_id}.json"


def save(task: VideoTask) -> Path:
    """Guarda el task de forma atómica: escribe a `.tmp` y renombra con `os.replace`."""
    config.VIDEO_TASKS_DIR.mkdir(parents=True, exist_ok=True)
    path = _task_path(task.task_id)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(
        json.dumps(asdict(task), ensure_ascii=False, indent=2, default=str),
        encoding="utf-8",
    )
    os.replace(tmp_path, path)
    return path


def load(task_id: str) -> VideoTask:
    """Carga un task por id. Lanza KeyError legible si no existe."""
    path = _task_path(task_id)
    if not path.is_file():
        raise KeyError(f"No existe ningún task de vídeo con id '{task_id}' en {path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    return VideoTask(**data)


def update(task_id: str, **fields_to_set: Any) -> VideoTask:
    """Carga el task, aplica los campos indicados, actualiza `updated_at` y guarda."""
    task = load(task_id)
    for key, value in fields_to_set.items():
        if key not in _FIELD_NAMES:
            raise RuntimeError(f"VideoTask no tiene el campo '{key}'")
        setattr(task, key, value)
    task.updated_at = datetime.now().isoformat(timespec="seconds")
    save(task)
    return task


def list_tasks(limit: int = 20, status: str | None = None) -> list[VideoTask]:
    """Lista tasks ordenados por `created_at` descendente, con filtro opcional por estado.

    `limit` <= 0 devuelve todos los tasks encontrados.
    """
    config.VIDEO_TASKS_DIR.mkdir(parents=True, exist_ok=True)
    tasks: list[VideoTask] = []
    for path in config.VIDEO_TASKS_DIR.glob("*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            tasks.append(VideoTask(**data))
        except Exception:
            continue  # fichero corrupto o a medio escribir: se ignora

    if status is not None:
        tasks = [t for t in tasks if t.status == status]

    tasks.sort(key=lambda t: t.created_at, reverse=True)

    if limit > 0:
        tasks = tasks[:limit]
    return tasks
