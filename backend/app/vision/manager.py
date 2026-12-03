from __future__ import annotations

import asyncio
from pathlib import Path

import yaml

from ..config import Settings
from ..database import Database
from ..event_bus import EventBus
from ..face import FaceRecognizer
from ..schemas import Camera, CameraCreate, CameraUpdate, Event
from .worker import CameraWorker


class CameraManager:
    def __init__(
        self,
        settings: Settings,
        database: Database,
        event_bus: EventBus,
        face_recognizer: FaceRecognizer,
    ) -> None:
        self.settings = settings
        self.database = database
        self.event_bus = event_bus
        self.face_recognizer = face_recognizer
        self.cameras: dict[str, Camera] = {}
        self.workers: dict[str, CameraWorker] = {}
        self.loop: asyncio.AbstractEventLoop | None = None
        self._load()

    def _load(self) -> None:
        path = self.settings.path(self.settings.camera_config)
        if not path.exists():
            return
        payload = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        for item in payload.get("cameras", []):
            camera = Camera(**item)
            self.cameras[camera.id] = camera

    def _save(self) -> None:
        path = self.settings.path(self.settings.camera_config)
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {"cameras": [camera.model_dump(exclude={"status", "fps", "last_seen", "error"}) for camera in self.cameras.values()]}
        path.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")

    async def start(self) -> None:
        self.loop = asyncio.get_running_loop()
        for camera in self.cameras.values():
            if camera.enabled:
                self.start_camera(camera.id)

    def stop(self) -> None:
        for worker in list(self.workers.values()):
            worker.stop()
        self.workers.clear()

    def _on_event(self, event: Event) -> None:
        saved, is_new = self.database.record_event(event)
        if self.loop:
            msg_type = "event.created" if is_new else "event.updated"
            asyncio.run_coroutine_threadsafe(
                self.event_bus.publish({"type": msg_type, "data": saved}),
                self.loop,
            )

    def start_camera(self, camera_id: str) -> Camera:
        camera = self.cameras[camera_id]
        if not self.loop:
            raise RuntimeError("Camera manager chua khoi dong")
        old = self.workers.pop(camera_id, None)
        if old:
            old.stop()
        worker = CameraWorker(
            camera, self.settings, self.loop, self._on_event, self.face_recognizer
        )
        self.workers[camera_id] = worker
        worker.start()
        return camera

    def start_all(self) -> list[Camera]:
        results = []
        for cid, cam in list(self.cameras.items()):
            try:
                results.append(self.start_camera(cid))
            except Exception:
                pass
        return results

    def stop_all(self) -> list[Camera]:
        for cid in list(self.cameras.keys()):
            try:
                self.stop_camera(cid)
            except Exception:
                pass
        return list(self.cameras.values())

    def stop_camera(self, camera_id: str) -> Camera:
        worker = self.workers.pop(camera_id, None)
        if worker:
            worker.stop()
        return self.cameras[camera_id]

    def add(self, payload: CameraCreate) -> Camera:
        if payload.id in self.cameras:
            raise ValueError("Camera ID da ton tai")
        camera = Camera(**payload.model_dump())
        self.cameras[camera.id] = camera
        self._save()
        if camera.enabled and self.loop:
            self.start_camera(camera.id)
        return camera

    def update(self, camera_id: str, payload: CameraUpdate) -> Camera:
        if camera_id not in self.cameras:
            raise KeyError(camera_id)
        camera = self.cameras[camera_id]
        updates = payload.model_dump(exclude_unset=True)
        need_restart = False
        if "source" in updates and updates["source"] != camera.source:
            need_restart = True
        if "process_every_n" in updates and updates["process_every_n"] != camera.process_every_n:
            need_restart = True
        if "min_score" in updates and updates["min_score"] != camera.min_score:
            need_restart = True

        for k, v in updates.items():
            setattr(camera, k, v)
        self._save()

        if need_restart and (camera.status == "online" or camera.status == "starting"):
            self.stop_camera(camera_id)
            if camera.enabled and self.loop:
                self.start_camera(camera_id)
        elif "enabled" in updates:
            if updates["enabled"] and camera.status == "offline" and self.loop:
                self.start_camera(camera_id)
            elif not updates["enabled"] and camera.status != "offline":
                self.stop_camera(camera_id)
        return camera

    def delete(self, camera_id: str) -> None:
        self.stop_camera(camera_id)
        self.cameras.pop(camera_id)
        self._save()

    def stream(self, camera_id: str):
        worker = self.workers.get(camera_id)
        if not worker:
            raise KeyError(camera_id)
        return worker.mjpeg_frames()

    def get_snapshot(self, camera_id: str) -> bytes | None:
        worker = self.workers.get(camera_id)
        if not worker:
            return None
        with worker.condition:
            return worker.latest_jpeg

    def capture_evidence(self, camera_id: str) -> Event:
        worker = self.workers.get(camera_id)
        if not worker:
            raise KeyError(camera_id)
        return worker.capture_evidence()

