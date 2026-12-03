import asyncio
from types import SimpleNamespace

import cv2
import numpy as np

from backend.app.schemas import Camera
from backend.app.vision.worker import CameraWorker


class NoFaceRecognizer:
    def identify(self, frame):
        return None


def test_manual_capture_persists_snapshot_and_emits_event(tmp_path):
    camera = Camera(
        id="camera-test",
        name="Camera Test",
        zone="Khu A",
        source="0",
    )
    settings = SimpleNamespace(
        path=lambda value: tmp_path / value,
        face_recognition_enabled=False,
    )
    emitted = []
    loop = asyncio.new_event_loop()
    worker = CameraWorker(camera, settings, loop, emitted.append, NoFaceRecognizer())
    ok, encoded = cv2.imencode(".jpg", np.zeros((120, 160, 3), dtype=np.uint8))
    assert ok
    worker.latest_jpeg = encoded.tobytes()

    event = worker.capture_evidence()

    loop.close()
    assert emitted == [event]
    assert event.state == "manual_capture"
    assert event.snapshot_url is not None
    assert (tmp_path / "data" / event.snapshot_url.lstrip("/")).is_file()
