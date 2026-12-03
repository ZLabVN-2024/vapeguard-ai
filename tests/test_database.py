from datetime import datetime, timezone

from backend.app.database import Database
from backend.app.schemas import Event, SignalScores


def test_student_and_event_identity_flow(tmp_path):
    database = Database(tmp_path / "vapeguard.db")
    now = datetime.now(timezone.utc)
    student = database.add_student(
        {
            "id": "student-1",
            "student_code": "HS001",
            "full_name": "Nguyen Van A",
            "class_name": "10A1",
            "face_image_url": "/student-faces/student-1.jpg",
            "face_embedding": [0.1, 0.2, 0.3],
            "consent_at": now.isoformat(),
            "active": True,
            "created_at": now.isoformat(),
        }
    )
    assert student["student_code"] == "HS001"
    assert "face_embedding" not in student

    database.add_event(
        Event(
            id="event-1",
            camera_id="camera-1",
            camera_name="Camera 1",
            zone="Tang 2",
            track_id=7,
            occurred_at=now,
            severity="high",
            score=0.9,
            state="confirmed",
            signals=SignalScores(device=0.9, hand_mouth=0.8, temporal=0.9),
            snapshot_url="/snapshots/event-1.jpg",
            student_id="student-1",
            student_name="Nguyen Van A",
            class_name="10A1",
            face_match_confidence=0.91,
            identity_status="possible_match",
        )
    )
    event = database.update_event_identity("event-1", "student-1", "verified")
    assert event is not None
    assert event["identity_status"] == "verified"
    assert event["student_name"] == "Nguyen Van A"

    removed = database.delete_student("student-1")
    assert removed is not None
    event_after_delete = database.list_events()[0]
    assert event_after_delete["student_id"] is None
    assert event_after_delete["identity_status"] == "rejected"


def test_event_deduplication_and_repeat_count(tmp_path):
    from datetime import timedelta

    database = Database(tmp_path / "vapeguard.db")
    t0 = datetime.now(timezone.utc)

    # First violation event
    ev1 = Event(
        id="event-101",
        camera_id="cam-01",
        camera_name="CAM-01 · Tường rào sau trường",
        zone="Khuôn viên sau",
        track_id=3,
        occurred_at=t0,
        severity="medium",
        score=0.76,
        state="confirmed",
        signals=SignalScores(device=0.75, hand_mouth=0.8, temporal=0.76),
        snapshot_url="/snapshots/ev1.jpg",
    )
    saved1, is_new1 = database.record_event(ev1)
    assert is_new1 is True
    assert saved1["id"] == "event-101"
    assert saved1["repeat_count"] == 1

    # Second violation by the same track 45 seconds later
    t1 = t0 + timedelta(seconds=45)
    ev2 = Event(
        id="event-102",
        camera_id="cam-01",
        camera_name="CAM-01 · Tường rào sau trường",
        zone="Khuôn viên sau",
        track_id=3,
        occurred_at=t1,
        severity="high",
        score=0.89,
        state="confirmed",
        signals=SignalScores(device=0.9, hand_mouth=0.88, temporal=0.89),
        snapshot_url="/snapshots/ev2_better.jpg",
    )
    saved2, is_new2 = database.record_event(ev2)
    assert is_new2 is False
    assert saved2["id"] == "event-101"
    assert saved2["repeat_count"] == 2
    assert saved2["score"] == 0.89
    assert saved2["severity"] == "high"
    assert saved2["snapshot_url"] == "/snapshots/ev2_better.jpg"
    assert saved2["last_occurred_at"] == t1.isoformat()

    # Total events in DB remains 1, not 2
    events = database.list_events()
    assert len(events) == 1
    assert events[0]["repeat_count"] == 2


def test_face_recognizer_compare(tmp_path):
    import numpy as np
    from backend.app.config import Settings
    from backend.app.face import FaceRecognizer

    settings = Settings()
    database = Database(tmp_path / "vapeguard.db")
    face_rec = FaceRecognizer(settings, database)

    # Empty database
    dummy = np.zeros((100, 100, 3), dtype=np.uint8)
    res = face_rec.compare_face(dummy)
    assert res["face_detected"] is True
    assert res["matched"] is False
