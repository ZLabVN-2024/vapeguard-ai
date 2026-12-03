from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str = "VapeGuard AI"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    frontend_origin: str = "http://localhost:5173"
    database_path: str = "data/vapeguard.db"
    camera_config: str = "config/cameras.yaml"
    model_path: str = "models/vape_best.pt"
    pose_model: str = "models/yolo11n-pose.pt"
    context_model: str = "models/yolo11n.pt"
    device: str = "0"
    require_cuda: bool = True
    inference_imgsz: int = 640
    inference_half: bool = True
    detection_conf: float = 0.30
    stream_max_size: int = 1280
    jpeg_quality: int = 80
    retention_days: int = 14
    face_recognition_enabled: bool = False
    face_match_threshold: float = 0.86
    face_min_size: int = 72
    cpu_threads: int = 4

    def path(self, value: str) -> Path:
        candidate = Path(value)
        return candidate if candidate.is_absolute() else PROJECT_ROOT / candidate


@lru_cache
def get_settings() -> Settings:
    return Settings()

