"""Modelos pydantic del contrato API de video (seccion 3 de docs/VIDEO_TEAM_PLAN.md).

Los nombres de campo son literales al contrato: el frontend (F-019) los
consume tal cual.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


# --------------------------------------------------------------------------- #
# 3.1 GET /api/video/models
# --------------------------------------------------------------------------- #


class VideoModelInfo(BaseModel):
    id: str
    label: str
    durations: list[int] | None
    duration_range: list[int] | None
    resolutions: list[str]
    aspect_ratios: list[str]
    default_duration: int
    default_resolution: str
    default_aspect_ratio: str
    audio_mode: str
    default_audio: bool
    supports_t2v: bool
    supports_i2v: bool
    supports_first_last: bool
    first_last_forces_duration: int | None
    accepts_local_image: bool
    forces_max_duration_at: list[str]
    forced_duration_value: int | None
    fps_options: list[int]
    default_fps: int | None
    supports_negative_prompt: bool
    typical_wait: str
    deprecated_on: str | None
    notes: str
    price_per_second: dict[str, float]
    unpriced_resolutions: list[str]


class VideoProviderInfo(BaseModel):
    name: str
    label: str
    key_env: str
    key_configured: bool
    is_mock: bool
    notes: str
    models: list[VideoModelInfo]


class VideoModelsResponse(BaseModel):
    pricing_updated: str
    currency: str
    mock_enabled: bool
    max_cost_usd: float
    providers: list[VideoProviderInfo]


# --------------------------------------------------------------------------- #
# 3.2 POST /api/video/estimate (y base de 3.4 POST /api/video/tasks)
# --------------------------------------------------------------------------- #


class VideoEstimateRequest(BaseModel):
    mode: str = "t2v"
    provider: str
    model: str
    prompt: str = ""
    negative_prompt: str | None = None
    duration: int | None = None
    resolution: str | None = None
    aspect_ratio: str | None = None
    audio: bool | None = None
    fps: int | None = None
    image_id: str | None = None
    last_image_id: str | None = None
    max_cost_usd: float | None = Field(None, gt=0)


class CostEstimate(BaseModel):
    cost_usd: float | None
    currency: str
    is_estimate: bool
    price_per_second: float | None
    duration_seconds: int
    resolution: str
    audio: bool
    pricing_updated: str
    note: str


class CostGuard(BaseModel):
    max_cost_usd: float
    effective_ceiling_usd: float
    would_block: bool
    block_code: str | None
    warning: str | None


class VideoEstimateBudget(BaseModel):
    window_hours: int
    budget_usd: float
    spent_usd: float
    remaining_usd: float
    would_exceed: bool


class VideoEstimateResponse(BaseModel):
    provider: str
    model: str
    mode: str
    params: dict[str, Any]
    normalization_notes: list[str]
    cost_estimate: CostEstimate
    cost_guard: CostGuard
    budget: VideoEstimateBudget


# --------------------------------------------------------------------------- #
# 3.3 POST /api/video/uploads (F-020, fuera de alcance de F-018)
# --------------------------------------------------------------------------- #


class VideoUploadResponse(BaseModel):
    image_id: str
    image_url: str
    filename: str
    content_type: str
    width: int
    height: int
    bytes: int


# --------------------------------------------------------------------------- #
# 3.4 POST /api/video/tasks
# --------------------------------------------------------------------------- #


class VideoTaskCreate(VideoEstimateRequest):
    # A blank prompt in /estimate is fine (cost-only, no submit); a blank prompt
    # in /tasks would submit a real, billable generation, so it is required here
    # (min_length rejects "", whitespace-only is rejected in video_service.create_task
    # with the empty_prompt domain error envelope).
    prompt: str = Field(..., min_length=1)
    title: str | None = None


class VideoTaskRead(BaseModel):
    task_id: str
    mode: str
    provider: str
    model: str
    model_label: str
    status: str
    title: str | None
    prompt: str
    negative_prompt: str | None
    params: dict[str, Any]
    normalization_notes: list[str]
    cost_estimate: dict[str, Any] | None
    cost_actual: dict[str, Any] | None
    video_url: str | None
    provider_video_url: str | None
    source_image_url: str | None
    last_image_url: str | None
    error: str | None
    error_code: str | None
    progress: float | None
    poll_count: int
    is_mock: bool
    created_at: datetime
    updated_at: datetime
    completed_at: datetime | None
    expires_at_hint: datetime | None
    duration_ms: int | None


# --------------------------------------------------------------------------- #
# 3.5 GET /api/video/tasks/{task_id}/status
# --------------------------------------------------------------------------- #


class VideoTaskStatusRead(BaseModel):
    task_id: str
    status: str
    progress: float | None
    poll_count: int
    updated_at: datetime
    completed_at: datetime | None
    video_url: str | None
    cost_actual_usd: float | None
    duration_ms: int | None
    error: str | None
    error_code: str | None


# --------------------------------------------------------------------------- #
# 3.6 GET /api/video/tasks
# --------------------------------------------------------------------------- #


class VideoTaskListResponse(BaseModel):
    items: list[VideoTaskRead]
    total: int
    limit: int
    offset: int


# --------------------------------------------------------------------------- #
# 3.7 GET /api/video/budget
# --------------------------------------------------------------------------- #


class VideoBudgetResponse(BaseModel):
    window_hours: int
    budget_usd: float
    spent_usd: float
    remaining_usd: float
    task_count: int
