import asyncio
from pathlib import Path
from unittest.mock import Mock

from backend.app.schemas import CameraCreate
from backend.app.vision.manager import CameraManager


class StubSettings:
    def __init__(self, camera_config: Path):
        self.camera_config = str(camera_config)

    def path(self, value: str) -> Path:
        return Path(value)


def make_manager(config_path: Path) -> CameraManager:
    return CameraManager(
        StubSettings(config_path),  # type: ignore[arg-type]
        Mock(),
        Mock(),
        Mock(),
    )


def test_empty_config_starts_without_any_camera(tmp_path):
    config = tmp_path / "cameras.yaml"
    config.write_text("cameras: []\n", encoding="utf-8")
    manager = make_manager(config)

    asyncio.run(manager.start())

    assert manager.cameras == {}
    assert manager.workers == {}


def test_camera_appears_only_after_user_adds_source(tmp_path):
    config = tmp_path / "cameras.yaml"
    config.write_text("cameras: []\n", encoding="utf-8")
    manager = make_manager(config)
    asyncio.run(manager.start())
    manager.start_camera = Mock(return_value=None)  # type: ignore[method-assign]

    camera = manager.add(
        CameraCreate(
            id="camera-san-truong",
            name="CAM · Sân trường",
            zone="Sân trường",
            source="0",
            enabled=True,
            process_every_n=2,
            min_score=0.65,
        )
    )

    assert list(manager.cameras) == ["camera-san-truong"]
    assert camera.source == "0"
    manager.start_camera.assert_called_once_with("camera-san-truong")
    assert "camera-san-truong" in config.read_text(encoding="utf-8")
