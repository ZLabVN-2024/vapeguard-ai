from __future__ import annotations

from .config import get_settings
from .database import Database
from .event_bus import EventBus
from .face import FaceRecognizer


settings = get_settings()
database = Database(settings.path(settings.database_path))
event_bus = EventBus()
face_recognizer = FaceRecognizer(settings, database)

