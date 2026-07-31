"""Configuración del MCP: lee claves y ajustes desde variables de entorno / .env.

Orden de búsqueda del archivo .env:
1. IMAGE_MCP_ENV_FILE (ruta explícita) si está definida.
2. .env junto al paquete image-mcp.
3. ../backend/.env (para reutilizar las claves del proyecto prompt-lab).
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv


def _enable_system_trust_store() -> None:
    """Usa el almacén de certificados del SO (incluye CA corporativas / proxies MITM).

    Evita errores 'CERTIFICATE_VERIFY_FAILED' en entornos con TLS interceptado.
    Se puede desactivar con IMAGE_MCP_DISABLE_TRUSTSTORE=1.
    """
    if os.environ.get("IMAGE_MCP_DISABLE_TRUSTSTORE") == "1":
        return
    try:
        import truststore

        truststore.inject_into_ssl()
    except Exception:
        pass


_enable_system_trust_store()


def _load_env() -> None:
    explicit = os.environ.get("IMAGE_MCP_ENV_FILE")
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit))

    pkg_root = Path(__file__).resolve().parent.parent  # image-mcp/
    candidates.append(pkg_root / ".env")
    candidates.append(pkg_root.parent / "backend" / ".env")

    for candidate in candidates:
        if candidate.is_file():
            # override=False: no pisar variables ya presentes en el entorno real.
            load_dotenv(candidate, override=False)


_load_env()


def _default_output_dir() -> Path:
    raw = os.environ.get("IMAGE_MCP_OUTPUT_DIR")
    if raw:
        return Path(raw).expanduser()
    return (Path(__file__).resolve().parent.parent / "output").resolve()


class Config:
    GEMINI_API_KEY: str = os.environ.get("GEMINI_API_KEY", "")
    GEMINI_API_BASE_URL: str = os.environ.get("GEMINI_API_BASE_URL", "")
    OPENAI_API_KEY: str = os.environ.get("OPENAI_API_KEY", "")
    OUTPUT_DIR: Path = _default_output_dir()

    FAL_KEY: str = os.environ.get("FAL_KEY", "")
    # Fallback a PYAPI_API_KEY: es el nombre real usado en backend/.env.
    PIAPI_KEY: str = os.environ.get("PIAPI_KEY") or os.environ.get("PYAPI_API_KEY", "")
    PIAPI_BASE_URL: str = (os.environ.get("PIAPI_BASE_URL") or os.environ.get("PYAPI_BASE_URL")
                           or "https://api.piapi.ai/api/v1/task")
    GEMINI_REST_BASE_URL: str = (os.environ.get("GEMINI_API_BASE_URL")
                                 or "https://generativelanguage.googleapis.com")
    VIDEO_DIR: Path = OUTPUT_DIR / "videos"
    VIDEO_TASKS_DIR: Path = OUTPUT_DIR / "video-tasks"
    VIDEO_MAX_COST_USD: float = float(os.environ.get("IMAGE_MCP_VIDEO_MAX_COST", "2.0"))


config = Config()
