from __future__ import annotations

import asyncio
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import cv2
import numpy as np

from ..config import Settings
from ..face import FaceRecognizer
from ..schemas import Camera, Event, SignalScores
from .engine import VisionEngine


class CameraWorker:
    def __init__(
        self,
        camera: Camera,
        settings: Settings,
        loop: asyncio.AbstractEventLoop,
        on_event: Callable[[Event], None],
        face_recognizer: FaceRecognizer,
    ) -> None:
        self.camera = camera
        self.settings = settings
        self.loop = loop
        self.on_event = on_event
        self.face_recognizer = face_recognizer
        self.stop_signal = threading.Event()
        self.condition = threading.Condition()
        self.latest_jpeg: bytes | None = None
        self.thread: threading.Thread | None = None
        self._frame_count = 0
        self._fps_started = time.monotonic()

    def start(self) -> None:
        if self.thread and self.thread.is_alive():
            return
        self.stop_signal.clear()
        self.camera.status = "starting"
        self.thread = threading.Thread(target=self._run, name=f"camera-{self.camera.id}", daemon=True)
        self.thread.start()

    def stop(self) -> None:
        self.stop_signal.set()
        if self.thread:
            self.thread.join(timeout=4)
        self.camera.status = "offline"

    def _source(self) -> int | str:
        if self.camera.source.isdigit():
            return int(self.camera.source)
        local_file = self.settings.path(self.camera.source)
        return str(local_file) if local_file.is_file() else self.camera.source

    def _run(self) -> None:
        source = self._source()
        capture = cv2.VideoCapture(source)
        if not capture.isOpened():
            self.camera.status = "error"
            self.camera.error = "Không thể mở nguồn camera"
            return
        loops_local_file = isinstance(source, str) and Path(source).is_file()
        try:
            engine = VisionEngine(self.settings)
        except Exception as exc:
            self.camera.status = "error"
            self.camera.error = str(exc)
            capture.release()
            return

        self.camera.status = "online"
        self.camera.error = None
        native_fps = float(capture.get(cv2.CAP_PROP_FPS) or 25.0)
        if native_fps <= 1.0 or native_fps > 120.0:
            native_fps = 25.0
        frame_interval = 1.0 / native_fps
        raw_index = 0
        try:
            while not self.stop_signal.is_set():
                tick_start = time.monotonic()
                ok, frame = capture.read()
                if not ok:
                    if loops_local_file:
                        capture.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        continue
                    self.camera.status = "error"
                    self.camera.error = "Mất luồng camera"
                    time.sleep(1)
                    continue
                raw_index += 1
                fh, fw = frame.shape[:2]
                if max(fh, fw) > self.settings.stream_max_size:
                    scale = self.settings.stream_max_size / max(fh, fw)
                    frame = cv2.resize(frame, (int(round(fw * scale)), int(round(fh * scale))))
                if raw_index % self.camera.process_every_n == 0:
                    ts = (raw_index / native_fps) if loops_local_file else None
                    annotated, decisions = engine.process(frame, self.camera.min_score, timestamp=ts)
                    for decision in decisions:
                        if decision.confirmed:
                            # Evidence image is cropped around the violating subject only
                            evidence = engine.get_evidence_image(decision.track_id, annotated)
                            self._emit_event(evidence, decision)
                else:
                    annotated = engine.annotate_latest(frame, self.camera.min_score)

                ok, encoded = cv2.imencode(
                    ".jpg",
                    annotated,
                    [cv2.IMWRITE_JPEG_QUALITY, self.settings.jpeg_quality],
                )
                if ok:
                    with self.condition:
                        self.latest_jpeg = encoded.tobytes()
                        self.condition.notify_all()
                self._frame_count += 1
                elapsed = time.monotonic() - self._fps_started
                if elapsed >= 1.5:
                    self.camera.fps = self._frame_count / elapsed
                    self._frame_count = 0
                    self._fps_started = time.monotonic()
                self.camera.last_seen = datetime.now(timezone.utc)
                if loops_local_file:
                    spent = time.monotonic() - tick_start
                    if spent < frame_interval:
                        time.sleep(frame_interval - spent)
        finally:
            capture.release()
            if self.camera.status != "error":
                self.camera.status = "offline"

    def _emit_event(self, frame, decision) -> None:
        event_id = str(uuid.uuid4())
        snapshot_dir = self.settings.path("data/snapshots")
        snapshot_dir.mkdir(parents=True, exist_ok=True)
        snapshot_path = snapshot_dir / f"{event_id}.jpg"
        cv2.imwrite(str(snapshot_path), frame)
        severity = "high" if decision.score >= 0.86 else "medium" if decision.score >= 0.75 else "low"
        face_match = self.face_recognizer.identify(frame)
        event = Event(
            id=event_id,
            camera_id=self.camera.id,
            camera_name=self.camera.name,
            zone=self.camera.zone,
            track_id=decision.track_id,
            occurred_at=datetime.now(timezone.utc),
            severity=severity,
            score=decision.score,
            state=str(decision.state),
            signals=SignalScores(
                device=decision.device,
                hand_mouth=decision.hand_mouth,
                smoke=decision.smoke,
                temporal=decision.temporal,
                conflict=decision.conflict,
            ),
            snapshot_url=f"/snapshots/{snapshot_path.name}",
            student_id=face_match.student_id if face_match else None,
            student_name=face_match.student_name if face_match else None,
            class_name=face_match.class_name if face_match else None,
            face_match_confidence=face_match.confidence if face_match else None,
            identity_status=(
                "possible_match"
                if face_match
                else "unknown"
                if self.settings.face_recognition_enabled
                else "disabled"
            ),
        )
        self.on_event(event)

    def capture_evidence(self) -> Event:
        """Persist the latest annotated frame as a manually captured review event."""
        with self.condition:
            jpeg = self.latest_jpeg
        if not jpeg:
            raise RuntimeError("Camera chua co khung hinh de chup")

        event_id = str(uuid.uuid4())
        snapshot_dir = self.settings.path("data/snapshots")
        snapshot_dir.mkdir(parents=True, exist_ok=True)
        snapshot_path = snapshot_dir / f"{event_id}.jpg"
        snapshot_path.write_bytes(jpeg)

        frame = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)
        face_match = self.face_recognizer.identify(frame) if frame is not None else None
        event = Event(
            id=event_id,
            camera_id=self.camera.id,
            camera_name=self.camera.name,
            zone=self.camera.zone,
            track_id=0,
            occurred_at=datetime.now(timezone.utc),
            severity="low",
            score=0.0,
            state="manual_capture",
            signals=SignalScores(),
            snapshot_url=f"/snapshots/{snapshot_path.name}",
            note="Ảnh bằng chứng do người giám sát chụp thủ công",
            student_id=face_match.student_id if face_match else None,
            student_name=face_match.student_name if face_match else None,
            class_name=face_match.class_name if face_match else None,
            face_match_confidence=face_match.confidence if face_match else None,
            identity_status=(
                "possible_match"
                if face_match
                else "unknown"
                if self.settings.face_recognition_enabled
                else "disabled"
            ),
        )
        self.on_event(event)
        return event

    def mjpeg_frames(self):
        while not self.stop_signal.is_set():
            with self.condition:
                self.condition.wait(timeout=2)
                frame = self.latest_jpeg
            if frame:
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + frame + b"\r\n"

