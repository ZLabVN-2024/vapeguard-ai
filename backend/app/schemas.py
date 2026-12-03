from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


CameraStatus = Literal["online", "offline", "starting", "error", "disabled"]
CameraSourceKind = Literal["usb", "file"]


class CameraSource(BaseModel):
    kind: CameraSourceKind
    value: str
    label: str
    available: bool
    detail: str


class CameraSourceProbeRequest(BaseModel):
    source: str = Field(min_length=1, max_length=2048)


class CameraSourceProbeResult(BaseModel):
    ok: bool
    detail: str
    width: int | None = None
    height: int | None = None
    fps: float | None = None


class CameraBase(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    zone: str = Field(min_length=2, max_length=120)
    source: str = Field(min_length=1, max_length=2048, description="USB index, local video, or RTSP/HTTP URL")
    enabled: bool = True
    process_every_n: int = Field(default=2, ge=1, le=30)
    min_score: float = Field(default=0.72, ge=0.1, le=1.0)


class CameraCreate(CameraBase):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{1,39}$")


class CameraUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=80)
    zone: str | None = Field(default=None, min_length=2, max_length=120)
    source: str | None = Field(default=None, min_length=1, max_length=2048)
    enabled: bool | None = None
    process_every_n: int | None = Field(default=None, ge=1, le=30)
    min_score: float | None = Field(default=None, ge=0.1, le=1.0)


class Camera(CameraBase):
    id: str
    status: CameraStatus = "offline"
    fps: float = 0.0
    last_seen: datetime | None = None
    error: str | None = None


class SignalScores(BaseModel):
    device: float = 0.0
    hand_mouth: float = 0.0
    smoke: float = 0.0
    temporal: float = 0.0
    conflict: float = 0.0


class Event(BaseModel):
    id: str
    camera_id: str
    camera_name: str
    zone: str
    track_id: int
    occurred_at: datetime
    severity: Literal["low", "medium", "high"]
    score: float
    status: Literal["new", "reviewing", "confirmed", "dismissed"] = "new"
    state: str
    signals: SignalScores
    snapshot_url: str | None = None
    note: str | None = None
    student_id: str | None = None
    student_name: str | None = None
    class_name: str | None = None
    face_match_confidence: float | None = None
    identity_status: Literal["disabled", "unknown", "possible_match", "verified", "rejected"] = "unknown"
    repeat_count: int = 1
    last_occurred_at: datetime | None = None


class EventUpdate(BaseModel):
    status: Literal["new", "reviewing", "confirmed", "dismissed"]
    note: str | None = Field(default=None, max_length=500)


class EventIdentityUpdate(BaseModel):
    student_id: str | None = None
    status: Literal["verified", "rejected"]


class Student(BaseModel):
    id: str
    student_code: str
    full_name: str
    class_name: str
    face_image_url: str
    consent_at: datetime
    active: bool = True
    created_at: datetime


class FaceMatchCandidate(BaseModel):
    student_id: str
    student_code: str
    student_name: str
    class_name: str
    confidence: float
    is_match: bool


class FaceCompareResult(BaseModel):
    face_detected: bool
    message: str
    matched: bool
    confidence: float = 0.0
    best_match: FaceMatchCandidate | None = None
    candidates: list[FaceMatchCandidate] = Field(default_factory=list)


class SampleStudentTemplate(BaseModel):
    id: str
    full_name: str
    class_name: str
    image_url: str
    description: str


class SystemStats(BaseModel):
    cameras_total: int
    cameras_online: int
    events_today: int
    high_risk_today: int
    avg_score_today: float
    gpu_name: str | None
    gpu_memory_used_mb: int | None
    gpu_memory_total_mb: int | None
    model_ready: bool
    model_path: str
    students_enrolled: int
    face_recognition_enabled: bool

