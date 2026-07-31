"""Fixtura raiz de la suite: fija DATA_DIR/DATABASE_URL a un directorio temporal
ANTES de importar `app` (pydantic-settings lee el entorno al construir Settings,
seccion 4.1 punto 14 de docs/VIDEO_TEAM_PLAN.md).
"""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

import pytest
from sqlalchemy import delete

_TMP_ROOT = Path(tempfile.mkdtemp(prefix="promptlab-backend-tests-"))
_DATA_DIR = _TMP_ROOT / "data"
_FIXTURES_DIR = _TMP_ROOT / "mock-fixtures"
_DATA_DIR.mkdir(parents=True, exist_ok=True)
_FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
(_FIXTURES_DIR / "sample-a.mp4").write_bytes(b"FAKE-MP4-BYTES-A")
(_FIXTURES_DIR / "sample-b.mp4").write_bytes(b"FAKE-MP4-BYTES-B")

os.environ["DATA_DIR"] = str(_DATA_DIR)
os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{(_DATA_DIR / 'lab.db').as_posix()}"
os.environ["GEMINI_API_KEY"] = "test-gemini-key"
os.environ["FAL_KEY"] = "test-fal-key"
os.environ["PIAPI_KEY"] = "test-piapi-key"
os.environ["VIDEO_MOCK_ENABLED"] = "true"
os.environ["VIDEO_MOCK_FIXTURES_DIR"] = str(_FIXTURES_DIR)
os.environ["VIDEO_MAX_COST_USD"] = "2.0"
os.environ["VIDEO_DAILY_BUDGET_USD"] = "10.0"
os.environ["VIDEO_POLL_TICK_SECONDS"] = "1"


@pytest.fixture(autouse=True)
async def _db_setup_and_teardown():
    """Crea el esquema (idempotente) y limpia video_tasks entre tests para aislar
    los calculos de presupuesto diario."""
    from app.database import async_session, init_db
    from app.models.video_task import VideoTask

    await init_db()
    yield
    async with async_session() as db:
        await db.execute(delete(VideoTask))
        await db.commit()


@pytest.fixture
def mock_fixtures_dir() -> Path:
    return _FIXTURES_DIR


@pytest.fixture
async def client():
    from httpx import ASGITransport, AsyncClient

    from app.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


def pytest_sessionfinish(session, exitstatus):
    shutil.rmtree(_TMP_ROOT, ignore_errors=True)
