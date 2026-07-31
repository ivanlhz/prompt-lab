from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_db
from app.schemas.video import (
    VideoBudgetResponse,
    VideoEstimateRequest,
    VideoEstimateResponse,
    VideoModelsResponse,
    VideoTaskCreate,
    VideoTaskListResponse,
    VideoTaskRead,
    VideoTaskStatusRead,
    VideoUploadResponse,
)
from app.services import video_service, video_upload_service
from app.video.errors import VideoError

router = APIRouter(prefix="/api/video", tags=["video"])


def _not_found(message: str) -> HTTPException:
    return HTTPException(
        status_code=404,
        detail={"code": "task_not_found", "message": message, "context": {}},
    )


def _domain_error(exc: VideoError) -> HTTPException:
    return HTTPException(
        status_code=400,
        detail={"code": exc.code, "message": exc.message, "context": exc.context},
    )


@router.get("/models", response_model=VideoModelsResponse)
async def get_models():
    return video_service.list_models()


@router.post("/estimate", response_model=VideoEstimateResponse)
async def post_estimate(body: VideoEstimateRequest, db: AsyncSession = Depends(get_db)):
    try:
        return await video_service.estimate(db, body)
    except VideoError as exc:
        raise _domain_error(exc)


@router.post("/uploads", response_model=VideoUploadResponse, status_code=201)
async def post_upload(image: UploadFile = File(...)):
    try:
        return await video_upload_service.save_upload(image)
    except VideoError as exc:
        raise _domain_error(exc)


@router.post("/tasks", response_model=VideoTaskRead, status_code=201)
async def post_task(body: VideoTaskCreate, db: AsyncSession = Depends(get_db)):
    try:
        return await video_service.create_task(db, body)
    except VideoError as exc:
        raise _domain_error(exc)


@router.get("/tasks", response_model=VideoTaskListResponse)
async def get_tasks(
    status: str | None = None,
    provider: str | None = None,
    mode: str | None = None,
    limit: int = 20,
    offset: int = 0,
    db: AsyncSession = Depends(get_db),
):
    limit = min(max(limit, 1), 100)
    offset = max(offset, 0)
    return await video_service.list_tasks(
        db, status=status, provider=provider, mode=mode, limit=limit, offset=offset
    )


@router.get("/budget", response_model=VideoBudgetResponse)
async def get_budget(db: AsyncSession = Depends(get_db)):
    return await video_service.budget(db)


@router.get("/tasks/{task_id}", response_model=VideoTaskRead)
async def get_task(task_id: str, db: AsyncSession = Depends(get_db)):
    task = await video_service.get_task(db, task_id)
    if not task:
        raise _not_found(f"No video task with id '{task_id}'.")
    return task


@router.get("/tasks/{task_id}/status", response_model=VideoTaskStatusRead)
async def get_task_status(task_id: str, db: AsyncSession = Depends(get_db)):
    task_status = await video_service.get_task_status(db, task_id)
    if not task_status:
        raise _not_found(f"No video task with id '{task_id}'.")
    return task_status


@router.post("/tasks/{task_id}/cancel", response_model=VideoTaskRead)
async def post_cancel_task(task_id: str, db: AsyncSession = Depends(get_db)):
    task = await video_service.cancel_task(db, task_id)
    if not task:
        raise _not_found(f"No video task with id '{task_id}'.")
    return task


@router.delete("/tasks/{task_id}", status_code=204)
async def delete_task(task_id: str, db: AsyncSession = Depends(get_db)):
    deleted = await video_service.delete_task(db, task_id)
    if not deleted:
        raise _not_found(f"No video task with id '{task_id}'.")


@router.get("/file/{path:path}")
async def get_video_file(path: str):
    videos_dir = settings.videos_dir.resolve()
    candidate = (videos_dir / path).resolve()

    if not candidate.is_relative_to(videos_dir):
        raise HTTPException(400, "Invalid file path.")
    if not candidate.is_file():
        raise HTTPException(404, "File not found.")

    return FileResponse(candidate)
