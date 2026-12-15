from datetime import datetime
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, HttpUrl


class CaptionStyleConfig(BaseModel):
    preset: Literal["classic", "bold_pop", "karaoke", "minimal"] = "bold_pop"
    font_family: str = "Arial"
    primary_color: str = "#FFFFFF"
    highlight_color: str = "#22D3EE"
    position: Literal["bottom", "center", "top"] = "bottom"
    show_emojis: bool = True
    font_size: int = Field(default=72, ge=24, le=120)


class ProjectOptions(BaseModel):
    num_clips: int = Field(default=5, ge=3, le=15)
    length_range: Literal["15-30s", "30-60s", "60-90s"] = "30-60s"
    aspect_ratio: Literal["9:16", "1:1", "16:9"] = "9:16"
    language: str = "auto"
    caption_style: CaptionStyleConfig = Field(default_factory=CaptionStyleConfig)
    topic_focus: Optional[str] = Field(default=None, max_length=200)
    reframe_mode: Literal["auto_track", "blur_letterbox", "center_crop"] = "blur_letterbox"
    intro_hook_overlay: bool = True
    progress_bar: bool = False
    watermark: bool = False
    bg_music_preset: Literal["none", "upbeat", "ambient", "dramatic"] = "none"
    resolution: Literal["720p", "1080p"] = "1080p"


class ValidateUrlRequest(BaseModel):
    url: str = Field(min_length=5, max_length=2048)


class VideoMetadataResponse(BaseModel):
    url: str
    title: str
    duration: float
    thumbnail: Optional[str] = None
    channel: Optional[str] = None
    extractor: Optional[str] = None
    is_direct_file: bool = False


class CreateProjectRequest(BaseModel):
    url: Optional[str] = Field(default=None, max_length=2048)
    source_s3_key: Optional[str] = None
    title: Optional[str] = Field(default=None, max_length=500)
    duration: Optional[float] = Field(default=None, ge=0)
    thumbnail: Optional[str] = None
    channel: Optional[str] = None
    tos_accepted: bool = True
    options: ProjectOptions = Field(default_factory=ProjectOptions)


class BatchCreateProjectRequest(BaseModel):
    urls: list[str] = Field(min_length=1, max_length=10)
    tos_accepted: bool = True
    options: ProjectOptions = Field(default_factory=ProjectOptions)


class PresignedUploadRequest(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content_type: str = "video/mp4"
    file_size_bytes: int = Field(gt=0)


class PresignedUploadResponse(BaseModel):
    upload_url: str
    s3_key: str
    expires_in: int = 3600


class JobOut(BaseModel):
    id: str
    type: str
    status: str
    progress: int
    error: Optional[str] = None
    logs: list[Any] = Field(default_factory=list)
    attempts: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ClipOut(BaseModel):
    id: str
    project_id: str
    start: float
    end: float
    title: str
    hook: str
    score: int
    score_breakdown: dict[str, Any]
    reasoning: str
    hashtags: list[str]
    suggested_caption: str
    caption_style: dict[str, Any]
    caption_overrides: Optional[list[Any]] = None
    render_options: dict[str, Any]
    status: str
    output_url: Optional[str] = None
    error_message: Optional[str] = None
    order_index: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class TranscriptOut(BaseModel):
    language: str
    full_text: str
    segments: list[Any]
    scene_cuts: list[float] = Field(default_factory=list)
    audio_peaks: list[float] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class ProjectOut(BaseModel):
    id: str
    source_url: Optional[str] = None
    source_type: str
    title: str
    channel: Optional[str] = None
    duration: float
    thumbnail: Optional[str] = None
    status: str
    current_stage: str
    progress: int
    error_message: Optional[str] = None
    options: dict[str, Any]
    share_token: str
    created_at: datetime
    updated_at: datetime
    clips: list[ClipOut] = Field(default_factory=list)
    jobs: list[JobOut] = Field(default_factory=list)
    transcript: Optional[TranscriptOut] = None

    model_config = {"from_attributes": True}


class ProjectSummaryOut(BaseModel):
    id: str
    source_url: Optional[str] = None
    source_type: str
    title: str
    channel: Optional[str] = None
    duration: float
    thumbnail: Optional[str] = None
    status: str
    current_stage: str
    progress: int
    share_token: str
    clip_count: int = 0
    created_at: datetime


class UpdateClipRequest(BaseModel):
    start: Optional[float] = Field(default=None, ge=0)
    end: Optional[float] = Field(default=None, gt=0)
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    hook: Optional[str] = Field(default=None, max_length=500)
    suggested_caption: Optional[str] = Field(default=None, max_length=1000)
    hashtags: Optional[list[str]] = None
    caption_style: Optional[CaptionStyleConfig] = None
    caption_overrides: Optional[list[dict[str, Any]]] = None
    render_options: Optional[dict[str, Any]] = None


class MergeClipsRequest(BaseModel):
    second_clip_id: str


class SplitClipRequest(BaseModel):
    split_at: float = Field(gt=0)


class RegenerateCopyRequest(BaseModel):
    tone: Optional[str] = Field(default="punchy", max_length=64)


class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    name: Optional[str] = Field(default=None, max_length=120)


class LoginRequest(BaseModel):
    email: str
    password: str


class OAuthSyncRequest(BaseModel):
    email: str
    name: Optional[str] = None
    google_id: str
    avatar_url: Optional[str] = None


class AuthResponse(BaseModel):
    access_token: str
    user: dict[str, Any]


class UpdateSettingsRequest(BaseModel):
    name: Optional[str] = Field(default=None, max_length=120)
    webhook_url: Optional[str] = Field(default=None, max_length=1024)
    email_notifications: Optional[bool] = None


class UsageResponse(BaseModel):
    plan: str
    credits: int
    monthly_videos_used: int
    monthly_videos_limit: int
    monthly_minutes_used: float
    monthly_minutes_limit: int
    max_resolution: str
    watermark_required: bool
    usage_reset_at: datetime


class DmcaRequest(BaseModel):
    reporter_name: str = Field(min_length=2, max_length=255)
    reporter_email: str = Field(min_length=5, max_length=255)
    target_url: str = Field(min_length=5, max_length=2048)
    project_id: Optional[str] = None
    work_description: str = Field(min_length=20, max_length=4000)
    good_faith_confirmed: bool
    signature: str = Field(min_length=2, max_length=255)
