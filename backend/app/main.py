from __future__ import annotations

import asyncio
import json
import sqlite3
import time
import uuid
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, Query, Response, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .runtime import database, event_bus, face_recognizer, settings
from .camera_sources import discover_camera_sources, probe_camera_source
from .schemas import (
    Camera,
    CameraCreate,
    CameraUpdate,
    CameraSource,
    CameraSourceProbeRequest,
    CameraSourceProbeResult,
    Event,
    EventIdentityUpdate,
    EventUpdate,
    FaceCompareResult,
    SampleStudentTemplate,
    Student,
    SystemStats,
)
from .training import training_manager
from .vision.manager import CameraManager


camera_manager = CameraManager(settings, database, event_bus, face_recognizer)


def purge_expired_snapshots() -> None:
    cutoff = time.time() - settings.retention_days * 86400
    snapshot_dir = settings.path("data/snapshots")
    if not snapshot_dir.exists():
        return
    for path in snapshot_dir.glob("*.jpg"):
        if path.stat().st_mtime < cutoff:
            path.unlink(missing_ok=True)


@asynccontextmanager
async def lifespan(_: FastAPI):
    database.purge(settings.retention_days)
    purge_expired_snapshots()
    await camera_manager.start()
    yield
    camera_manager.stop()
    await training_manager.stop()


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="AI Vision vape event detection with optional, human-reviewed face matching",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin, "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

snapshots = settings.path("data/snapshots")
snapshots.mkdir(parents=True, exist_ok=True)
app.mount("/snapshots", StaticFiles(directory=snapshots), name="snapshots")
student_faces = settings.path("data/student_faces")
student_faces.mkdir(parents=True, exist_ok=True)
app.mount("/student-faces", StaticFiles(directory=student_faces), name="student-faces")
sample_students = settings.path("data/sample_students")
sample_students.mkdir(parents=True, exist_ok=True)
app.mount("/sample-students", StaticFiles(directory=sample_students), name="sample-students")


@app.get("/api/health")
def health() -> dict:
    gpu: dict = {"available": False, "name": None}
    try:
        import torch

        gpu = {
            "available": torch.cuda.is_available(),
            "name": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
            "torch": torch.__version__,
            "cuda": torch.version.cuda,
        }
    except ImportError:
        pass
    return {
        "status": "ok" if (gpu["available"] or not settings.require_cuda) else "degraded",
        "gpu": gpu,
        "require_cuda": settings.require_cuda,
        "model_ready": settings.path(settings.model_path).exists(),
        "zero_shot_fallback": not settings.path(settings.model_path).exists(),
        "face_recognition_enabled": settings.face_recognition_enabled,
    }


@app.get("/api/stats", response_model=SystemStats)
def stats() -> SystemStats:
    daily = database.stats_today()
    gpu_name = None
    gpu_used = None
    gpu_total = None
    try:
        import torch

        if torch.cuda.is_available() and settings.device.lower() != "cpu":
            gpu_name = torch.cuda.get_device_name(0)
            gpu_used = int(torch.cuda.memory_allocated(0) / 1024**2)
            gpu_total = int(torch.cuda.get_device_properties(0).total_memory / 1024**2)
    except ImportError:
        pass
    return SystemStats(
        cameras_total=len(camera_manager.cameras),
        cameras_online=sum(c.status == "online" for c in camera_manager.cameras.values()),
        events_today=int(daily["total"]),
        high_risk_today=int(daily["high"]),
        avg_score_today=float(daily["avg_score"]),
        gpu_name=gpu_name,
        gpu_memory_used_mb=gpu_used,
        gpu_memory_total_mb=gpu_total,
        model_ready=settings.path(settings.model_path).exists(),
        model_path=settings.model_path,
        students_enrolled=len(database.list_students()),
        face_recognition_enabled=settings.face_recognition_enabled,
    )


@app.get("/api/cameras", response_model=list[Camera])
def list_cameras() -> list[Camera]:
    return list(camera_manager.cameras.values())


@app.get("/api/camera-sources", response_model=list[CameraSource])
def list_camera_sources() -> list[CameraSource]:
    configured = (camera.source for camera in camera_manager.cameras.values())
    return discover_camera_sources(settings.path("."), configured)


@app.post("/api/camera-sources/probe", response_model=CameraSourceProbeResult)
def probe_source(payload: CameraSourceProbeRequest) -> dict:
    """Verify a physical USB camera or CCTV URL before it can be saved."""
    return probe_camera_source(payload.source)


@app.post("/api/cameras", response_model=Camera, status_code=201)
def add_camera(payload: CameraCreate) -> Camera:
    try:
        return camera_manager.add(payload)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.patch("/api/cameras/{camera_id}", response_model=Camera)
def update_camera(camera_id: str, payload: CameraUpdate) -> Camera:
    if camera_id not in camera_manager.cameras:
        raise HTTPException(status_code=404, detail="Camera khong ton tai")
    try:
        return camera_manager.update(camera_id, payload)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/cameras/{camera_id}/start", response_model=Camera)
def start_camera(camera_id: str) -> Camera:
    if camera_id not in camera_manager.cameras:
        raise HTTPException(status_code=404, detail="Camera khong ton tai")
    return camera_manager.start_camera(camera_id)


@app.post("/api/cameras/start-all", response_model=list[Camera])
def start_all_cameras() -> list[Camera]:
    return camera_manager.start_all()


@app.post("/api/cameras/stop-all", response_model=list[Camera])
def stop_all_cameras() -> list[Camera]:
    return camera_manager.stop_all()


@app.post("/api/cameras/{camera_id}/stop", response_model=Camera)
def stop_camera(camera_id: str) -> Camera:
    if camera_id not in camera_manager.cameras:
        raise HTTPException(status_code=404, detail="Camera khong ton tai")
    return camera_manager.stop_camera(camera_id)


@app.delete("/api/cameras/{camera_id}", status_code=204)
def delete_camera(camera_id: str) -> None:
    if camera_id not in camera_manager.cameras:
        raise HTTPException(status_code=404, detail="Camera khong ton tai")
    camera_manager.delete(camera_id)


@app.get("/api/cameras/{camera_id}/stream")
def stream_camera(camera_id: str) -> StreamingResponse:
    try:
        frames = camera_manager.stream(camera_id)
    except KeyError as exc:
        raise HTTPException(status_code=409, detail="Camera chua chay") from exc
    return StreamingResponse(frames, media_type="multipart/x-mixed-replace; boundary=frame")


@app.api_route("/api/cameras/{camera_id}/snapshot", methods=["GET", "HEAD"])
def camera_snapshot(camera_id: str) -> Response:
    if camera_id not in camera_manager.cameras:
        raise HTTPException(status_code=404, detail="Camera khong ton tai")
    jpeg = camera_manager.get_snapshot(camera_id)
    if not jpeg:
        raise HTTPException(status_code=503, detail="Camera chua co khung hinh")
    return Response(
        content=jpeg,
        media_type="image/jpeg",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Pragma": "no-cache",
            "Expires": "0",
        },
    )


@app.post("/api/videos/upload")
async def upload_video(file: UploadFile = File()) -> dict:
    """Import a video file so it can be used directly as a camera stream source."""
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in {".mp4", ".avi", ".mkv", ".mov", ".webm"}:
        raise HTTPException(status_code=422, detail="Chỉ hỗ trợ video MP4, AVI, MKV, MOV, WEBM")
    upload_dir = settings.path("data/demo/uploads")
    upload_dir.mkdir(parents=True, exist_ok=True)
    stem = "".join(c if c.isalnum() else "_" for c in Path(file.filename or "video").stem)[:40] or "video"
    target = upload_dir / f"{stem}_{uuid.uuid4().hex[:6]}{suffix}"
    size = 0
    with target.open("wb") as out:
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > 1024 * 1024 * 1024:
                out.close()
                target.unlink(missing_ok=True)
                raise HTTPException(status_code=413, detail="Video vượt quá 1 GB")
            out.write(chunk)
    capture = cv2.VideoCapture(str(target))
    ok = capture.isOpened() and capture.read()[0]
    capture.release()
    if not ok:
        target.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail="Không đọc được video, vui lòng thử tệp khác")
    return {"source": target.relative_to(settings.path(".")).as_posix(), "name": file.filename}


@app.post("/api/cameras/{camera_id}/capture", response_model=Event, status_code=201)
def capture_camera_evidence(camera_id: str) -> Event:
    if camera_id not in camera_manager.cameras:
        raise HTTPException(status_code=404, detail="Camera khong ton tai")
    try:
        return camera_manager.capture_evidence(camera_id)
    except KeyError as exc:
        raise HTTPException(status_code=409, detail="Camera chua chay") from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.get("/api/events", response_model=list[Event])
def list_events(
    limit: int = Query(default=100, ge=1, le=500),
    camera_id: str | None = None,
    status: str | None = None,
) -> list[dict]:
    return database.list_events(limit, camera_id, status)


@app.patch("/api/events/{event_id}", response_model=Event)
async def update_event(event_id: str, payload: EventUpdate) -> dict:
    event = database.update_event(event_id, payload.status, payload.note)
    if not event:
        raise HTTPException(status_code=404, detail="Su kien khong ton tai")
    await event_bus.publish({"type": "event.updated", "data": event})
    return event


@app.patch("/api/events/{event_id}/identity", response_model=Event)
async def update_event_identity(event_id: str, payload: EventIdentityUpdate) -> dict:
    if payload.status == "verified" and not payload.student_id:
        raise HTTPException(status_code=422, detail="Cần chọn học sinh để xác minh")
    event = database.update_event_identity(event_id, payload.student_id, payload.status)
    if not event:
        raise HTTPException(status_code=404, detail="Sự kiện hoặc học sinh không tồn tại")
    await event_bus.publish({"type": "event.identity_updated", "data": event})
    return event


@app.get("/api/students", response_model=list[Student])
def list_students() -> list[dict]:
    return database.list_students()


@app.get("/api/sample-students", response_model=list[SampleStudentTemplate])
def list_sample_students() -> list[dict]:
    meta = [
        {
            "id": "sample-tran-quoc-bao",
            "full_name": "Trần Quốc Bảo",
            "class_name": "12C1",
            "image_url": "/sample-students/hs_tran_quoc_bao.jpg",
            "description": "Ảnh chân dung mẫu học sinh nam (khu vực tường rào)",
        },
        {
            "id": "sample-nguyen-hoang-nam",
            "full_name": "Nguyễn Hoàng Nam",
            "class_name": "11A2",
            "image_url": "/sample-students/hs_nguyen_hoang_nam.jpg",
            "description": "Ảnh chân dung mẫu học sinh nam (khu vực cầu thang)",
        },
        {
            "id": "sample-le-minh-quan",
            "full_name": "Lê Minh Quân",
            "class_name": "10A4",
            "image_url": "/sample-students/hs_le_minh_quan.jpg",
            "description": "Ảnh chân dung mẫu học sinh nam (khu vực nhà xe)",
        },
        {
            "id": "sample-dang-tuan-kiet",
            "full_name": "Đặng Tuấn Kiệt",
            "class_name": "11B3",
            "image_url": "/sample-students/hs_dang_tuan_kiet.jpg",
            "description": "Ảnh chân dung mẫu học sinh nam (khuôn viên sân sau)",
        },
        {
            "id": "sample-pham-duc-duy",
            "full_name": "Phạm Đức Duy",
            "class_name": "10A1",
            "image_url": "/sample-students/hs_lop_hoc_mau_1.jpg",
            "description": "Ảnh chân dung mẫu học sinh trong lớp học",
        },
        {
            "id": "sample-vu-ha-my",
            "full_name": "Vũ Hà My",
            "class_name": "10A1",
            "image_url": "/sample-students/hs_lop_hoc_mau_2.jpg",
            "description": "Ảnh chân dung mẫu học sinh nữ trong lớp học",
        },
    ]
    results = []
    for item in meta:
        file_name = Path(item["image_url"]).name
        if (sample_students / file_name).exists():
            results.append(item)
    return results


@app.post("/api/students/compare-face", response_model=FaceCompareResult)
async def compare_face(
    face_image: UploadFile = File(),
    target_student_id: str | None = Form(default=None),
) -> dict:
    content = await face_image.read()
    if len(content) > 8 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Ảnh vượt quá giới hạn 8 MB")
    image = cv2.imdecode(np.frombuffer(content, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise HTTPException(status_code=422, detail="Tệp không phải ảnh hợp lệ")
    return face_recognizer.compare_face(image, target_student_id)


@app.post("/api/students", response_model=Student, status_code=201)
async def add_student(
    full_name: str = Form(min_length=2, max_length=100),
    class_name: str = Form(min_length=1, max_length=40),
    student_code: str = Form(default=""),
    consent_confirmed: bool = Form(default=True),
    face_image: UploadFile = File(),
) -> dict:
    if not consent_confirmed:
        raise HTTPException(status_code=422, detail="Cần xác nhận căn cứ và sự đồng thuận hợp lệ")
    content = await face_image.read()
    if len(content) > 8 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Ảnh vượt quá giới hạn 8 MB")
    image = cv2.imdecode(np.frombuffer(content, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise HTTPException(status_code=422, detail="Tệp không phải ảnh hợp lệ")
    try:
        embedding = face_recognizer.encode_enrollment(image)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    student_id = str(uuid.uuid4())
    image_path = student_faces / f"{student_id}.jpg"
    cv2.imwrite(str(image_path), image, [cv2.IMWRITE_JPEG_QUALITY, 88])
    now = datetime.now(timezone.utc).isoformat()

    code = student_code.strip()
    if not code:
        clean_class = "".join(c for c in class_name if c.isalnum()).upper() or "HS"
        code = f"HS-{clean_class}-{uuid.uuid4().hex[:4].upper()}"

    max_attempts = 3
    for attempt in range(max_attempts):
        try:
            return database.add_student(
                {
                    "id": student_id,
                    "student_code": code,
                    "full_name": full_name.strip(),
                    "class_name": class_name.strip(),
                    "face_image_url": f"/student-faces/{image_path.name}",
                    "face_embedding": embedding,
                    "consent_at": now,
                    "active": True,
                    "created_at": now,
                }
            )
        except sqlite3.IntegrityError as exc:
            if attempt == max_attempts - 1:
                image_path.unlink(missing_ok=True)
                raise HTTPException(status_code=409, detail="Mã học sinh đã tồn tại") from exc
            clean_class = "".join(c for c in class_name if c.isalnum()).upper() or "HS"
            code = f"HS-{clean_class}-{uuid.uuid4().hex[:4].upper()}"


@app.delete("/api/students/{student_id}", status_code=204)
def delete_student(student_id: str) -> None:
    student = database.delete_student(student_id)
    if not student:
        raise HTTPException(status_code=404, detail="Học sinh không tồn tại")
    image_name = Path(student["face_image_url"]).name
    (student_faces / image_name).unlink(missing_ok=True)


class TrainingRequest(BaseModel):
    epochs: int = Field(default=30, ge=1, le=1000)
    batch: int = Field(default=16, ge=1, le=256)
    model: str = Field(default="yolo11s.pt", pattern=r"^[a-zA-Z0-9_.-]+$")


@app.get("/api/training")
def training_status() -> dict:
    return training_manager.status()


@app.post("/api/training/start", status_code=202)
async def training_start(payload: TrainingRequest) -> dict:
    try:
        await training_manager.start(payload.epochs, payload.batch, payload.model)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return training_manager.status()


@app.post("/api/training/stop")
async def training_stop() -> dict:
    await training_manager.stop()
    return training_manager.status()


@app.websocket("/ws/events")
async def events_socket(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        async for message in event_bus.subscribe():
            await websocket.send_text(json.dumps(message, ensure_ascii=False))
    except (WebSocketDisconnect, asyncio.CancelledError):
        return


# A production build can be served from the same LAN endpoint as the API.
frontend_dist = settings.path("frontend/dist")
if frontend_dist.exists():
    app.mount("/", StaticFiles(directory=frontend_dist, html=True), name="frontend")

