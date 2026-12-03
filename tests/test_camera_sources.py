import numpy as np

from backend.app import camera_sources
from backend.app.camera_sources import discover_camera_sources, probe_camera_source


def test_discovers_demo_videos_without_inventing_configured_usb(tmp_path):
    demo = tmp_path / "data" / "demo" / "classroom"
    demo.mkdir(parents=True)
    (demo / "students.mp4").write_bytes(b"video")
    (demo / "notes.txt").write_text("ignore", encoding="utf-8")

    sources = discover_camera_sources(tmp_path, configured=["999"])

    video = next(source for source in sources if source.kind == "file")
    assert not [source for source in sources if source.kind == "usb" and source.value == "999"]
    assert video.value == "data/demo/classroom/students.mp4"
    assert video.available is True


def test_keeps_missing_configured_video_visible(tmp_path):
    sources = discover_camera_sources(tmp_path, configured=["data/demo/missing.mp4"])
    file_sources = [source for source in sources if source.kind == "file"]
    assert len(file_sources) == 1
    assert file_sources[0].kind == "file"
    assert file_sources[0].available is False


def test_probe_rejects_non_camera_url():
    result = probe_camera_source("file:///tmp/not-a-camera.mp4")
    assert result["ok"] is False
    assert "rtsp://" in str(result["detail"])


def test_probe_accepts_stream_after_reading_frame(monkeypatch):
    class FakeCapture:
        def open(self, *_args):
            return True

        def isOpened(self):
            return True

        def read(self):
            return True, np.zeros((720, 1280, 3), dtype=np.uint8)

        def get(self, _prop):
            return 25.0

        def release(self):
            return None

    monkeypatch.setattr(camera_sources.cv2, "VideoCapture", FakeCapture)
    result = probe_camera_source("rtsp://camera.local/stream")
    assert result == {
        "ok": True,
        "detail": "Đã kết nối và đọc được hình ảnh trực tiếp.",
        "width": 1280,
        "height": 720,
        "fps": 25.0,
    }
