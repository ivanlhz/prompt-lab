"""Tests de image_mcp.video_store: persistencia atómica de tasks de vídeo."""

from __future__ import annotations

import pytest

from image_mcp import video_store
from image_mcp.video_store import VideoTask


@pytest.fixture(autouse=True)
def _tasks_dir(tmp_path, monkeypatch):
    """Redirige config.VIDEO_TASKS_DIR a un directorio temporal por test."""
    monkeypatch.setattr(video_store.config, "VIDEO_TASKS_DIR", tmp_path)
    return tmp_path


def _make_task(task_id: str, status: str = "queued", created_at: str = "2026-07-31T12:00:00") -> VideoTask:
    return VideoTask(
        schema_version=1,
        task_id=task_id,
        provider="gemini",
        model="veo-3.1-lite-generate-preview",
        status=status,
        prompt="a cat riding a bicycle",
        params={"duration": 4, "resolution": "720p"},
        normalization_notes=[],
        native={},
        cost_estimate={"cost_usd": 0.20},
        cost_actual=None,
        created_at=created_at,
        updated_at=created_at,
        completed_at=None,
        expires_at_hint=None,
        video_url=None,
        video_path=None,
        error=None,
        poll_count=0,
        raw_last_status=None,
    )


def test_new_task_id_tiene_el_formato_esperado():
    task_id = video_store.new_task_id()
    assert task_id.startswith("vid_")
    parts = task_id.split("_")
    assert len(parts) == 3
    assert len(parts[2]) == 6  # 6 hex


def test_round_trip_save_load(_tasks_dir):
    task = _make_task("vid_20260731-120000_aaaaaa")
    video_store.save(task)

    loaded = video_store.load(task.task_id)

    assert loaded == task


def test_save_es_atomico_no_deja_tmp(_tasks_dir):
    task = _make_task("vid_20260731-120000_bbbbbb")
    path = video_store.save(task)

    tmp_path = path.with_suffix(path.suffix + ".tmp")
    assert path.exists()
    assert not tmp_path.exists()


def test_load_task_inexistente_lanza_keyerror(_tasks_dir):
    with pytest.raises(KeyError):
        video_store.load("vid_no-existe_000000")


def test_update_parcial_mantiene_campos_no_tocados(_tasks_dir):
    task = _make_task("vid_20260731-120000_cccccc")
    video_store.save(task)

    updated = video_store.update(task.task_id, status="completed", poll_count=3)

    assert updated.status == "completed"
    assert updated.poll_count == 3
    assert updated.prompt == task.prompt  # no tocado
    assert updated.updated_at != task.updated_at  # se refresca en cada update

    # Y el cambio persiste en disco.
    reloaded = video_store.load(task.task_id)
    assert reloaded.status == "completed"
    assert reloaded.poll_count == 3


def test_update_campo_desconocido_lanza_error(_tasks_dir):
    task = _make_task("vid_20260731-120000_dddddd")
    video_store.save(task)

    with pytest.raises(RuntimeError):
        video_store.update(task.task_id, campo_inventado="x")


def test_list_tasks_ordenado_por_created_at_desc(_tasks_dir):
    older = _make_task("vid_20260731-090000_111111", created_at="2026-07-31T09:00:00")
    newer = _make_task("vid_20260731-150000_222222", created_at="2026-07-31T15:00:00")
    middle = _make_task("vid_20260731-120000_333333", created_at="2026-07-31T12:00:00")
    for t in (older, newer, middle):
        video_store.save(t)

    tasks = video_store.list_tasks(limit=10)

    assert [t.task_id for t in tasks] == [newer.task_id, middle.task_id, older.task_id]


def test_list_tasks_filtrado_por_status(_tasks_dir):
    queued = _make_task("vid_20260731-090000_444444", status="queued")
    completed = _make_task("vid_20260731-100000_555555", status="completed")
    for t in (queued, completed):
        video_store.save(t)

    tasks = video_store.list_tasks(limit=10, status="completed")

    assert len(tasks) == 1
    assert tasks[0].task_id == completed.task_id


def test_list_tasks_respeta_limit(_tasks_dir):
    for i in range(5):
        video_store.save(
            _make_task(f"vid_20260731-0900{i:02d}_{i:06d}", created_at=f"2026-07-31T09:0{i}:00")
        )

    tasks = video_store.list_tasks(limit=2)

    assert len(tasks) == 2
