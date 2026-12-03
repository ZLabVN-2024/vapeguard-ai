from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .schemas import Event


class Database:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._lock = threading.RLock()
        self._init()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, check_same_thread=False)
        connection.row_factory = sqlite3.Row
        return connection

    def _init(self) -> None:
        with self._connect() as db:
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS events (
                    id TEXT PRIMARY KEY,
                    camera_id TEXT NOT NULL,
                    camera_name TEXT NOT NULL,
                    zone TEXT NOT NULL,
                    track_id INTEGER NOT NULL,
                    occurred_at TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    score REAL NOT NULL,
                    status TEXT NOT NULL,
                    state TEXT NOT NULL,
                    signals TEXT NOT NULL,
                    snapshot_url TEXT,
                    note TEXT
                )
                """
            )
            db.execute("CREATE INDEX IF NOT EXISTS idx_events_time ON events(occurred_at DESC)")
            db.execute("CREATE INDEX IF NOT EXISTS idx_events_camera ON events(camera_id)")
            columns = {row[1] for row in db.execute("PRAGMA table_info(events)").fetchall()}
            event_columns = {
                "student_id": "TEXT",
                "student_name": "TEXT",
                "class_name": "TEXT",
                "face_match_confidence": "REAL",
                "identity_status": "TEXT NOT NULL DEFAULT 'unknown'",
                "repeat_count": "INTEGER NOT NULL DEFAULT 1",
                "last_occurred_at": "TEXT",
            }
            for name, definition in event_columns.items():
                if name not in columns:
                    db.execute(f"ALTER TABLE events ADD COLUMN {name} {definition}")
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS students (
                    id TEXT PRIMARY KEY,
                    student_code TEXT NOT NULL UNIQUE,
                    full_name TEXT NOT NULL,
                    class_name TEXT NOT NULL,
                    face_image_url TEXT NOT NULL,
                    face_embedding TEXT NOT NULL,
                    consent_at TEXT NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                )
                """
            )
            db.execute("CREATE INDEX IF NOT EXISTS idx_students_class ON students(class_name)")

    def record_event(self, event: Event, window_seconds: int = 300) -> tuple[dict[str, Any], bool]:
        """Insert a new event or deduplicate into an existing ongoing incident.

        Returns (event_dict, is_new).
        """
        values = event.model_dump(mode="json")
        values["signals"] = json.dumps(values["signals"], ensure_ascii=False)
        if not values.get("last_occurred_at"):
            values["last_occurred_at"] = values["occurred_at"]
        if not values.get("repeat_count"):
            values["repeat_count"] = 1

        # Manual captures are always standalone records
        if event.state == "manual_capture":
            with self._lock, self._connect() as db:
                db.execute(
                    """
                    INSERT OR REPLACE INTO events
                    (id, camera_id, camera_name, zone, track_id, occurred_at, severity,
                     score, status, state, signals, snapshot_url, note, student_id,
                     student_name, class_name, face_match_confidence, identity_status,
                     repeat_count, last_occurred_at)
                    VALUES (:id, :camera_id, :camera_name, :zone, :track_id, :occurred_at,
                            :severity, :score, :status, :state, :signals, :snapshot_url, :note,
                            :student_id, :student_name, :class_name, :face_match_confidence,
                            :identity_status, :repeat_count, :last_occurred_at)
                    """,
                    values,
                )
                row = db.execute("SELECT * FROM events WHERE id = ?", (event.id,)).fetchone()
            return self._row(row), True

        # Automated detection: check for recent active incident on same camera
        cutoff = (event.occurred_at - timedelta(seconds=window_seconds)).isoformat()
        with self._lock, self._connect() as db:
            candidates = db.execute(
                """
                SELECT * FROM events
                WHERE camera_id = ?
                  AND status != 'dismissed'
                  AND (occurred_at >= ? OR (last_occurred_at IS NOT NULL AND last_occurred_at >= ?))
                ORDER BY occurred_at DESC
                """,
                (event.camera_id, cutoff, cutoff),
            ).fetchall()

            matched_row = None
            for cand in candidates:
                # 1. Same identified student
                if event.student_id and cand["student_id"] == event.student_id:
                    matched_row = cand
                    break
                # 2. Same track ID
                if event.track_id > 0 and cand["track_id"] == event.track_id:
                    matched_row = cand
                    break
                # 3. Same camera within short window (90s) without student conflict
                cand_last = cand["last_occurred_at"] or cand["occurred_at"]
                if cand_last:
                    try:
                        cand_time = datetime.fromisoformat(cand_last)
                        if abs((event.occurred_at - cand_time).total_seconds()) <= 90:
                            if not (event.student_id and cand["student_id"] and event.student_id != cand["student_id"]):
                                matched_row = cand
                                break
                    except Exception:
                        pass

            if matched_row is not None:
                # Deduplicate: update existing event
                target_id = matched_row["id"]
                new_repeat_count = int(matched_row["repeat_count"] or 1) + 1
                new_last_occurred = event.occurred_at.isoformat()

                # Keep highest score & clearer snapshot
                best_score = max(float(matched_row["score"]), float(event.score))
                severity_ranks = {"low": 1, "medium": 2, "high": 3}
                best_severity = (
                    event.severity
                    if severity_ranks.get(event.severity, 1) > severity_ranks.get(matched_row["severity"], 1)
                    else matched_row["severity"]
                )
                snapshot_url = (
                    event.snapshot_url
                    if float(event.score) >= float(matched_row["score"]) and event.snapshot_url
                    else matched_row["snapshot_url"]
                )
                signals = (
                    values["signals"]
                    if float(event.score) >= float(matched_row["score"])
                    else matched_row["signals"]
                )

                # Update student identity if previously unknown
                student_id = event.student_id or matched_row["student_id"]
                student_name = event.student_name or matched_row["student_name"]
                class_name = event.class_name or matched_row["class_name"]
                face_conf = (
                    event.face_match_confidence
                    if event.student_id
                    else matched_row["face_match_confidence"]
                )
                identity_status = (
                    event.identity_status
                    if event.student_id
                    else matched_row["identity_status"]
                )

                db.execute(
                    """
                    UPDATE events
                    SET repeat_count = ?,
                        last_occurred_at = ?,
                        score = ?,
                        severity = ?,
                        snapshot_url = ?,
                        signals = ?,
                        student_id = ?,
                        student_name = ?,
                        class_name = ?,
                        face_match_confidence = ?,
                        identity_status = ?
                    WHERE id = ?
                    """,
                    (
                        new_repeat_count,
                        new_last_occurred,
                        best_score,
                        best_severity,
                        snapshot_url,
                        signals,
                        student_id,
                        student_name,
                        class_name,
                        face_conf,
                        identity_status,
                        target_id,
                    ),
                )
                row = db.execute("SELECT * FROM events WHERE id = ?", (target_id,)).fetchone()
                return self._row(row), False

            # No match: insert new event
            db.execute(
                """
                INSERT OR REPLACE INTO events
                (id, camera_id, camera_name, zone, track_id, occurred_at, severity,
                 score, status, state, signals, snapshot_url, note, student_id,
                 student_name, class_name, face_match_confidence, identity_status,
                 repeat_count, last_occurred_at)
                VALUES (:id, :camera_id, :camera_name, :zone, :track_id, :occurred_at,
                        :severity, :score, :status, :state, :signals, :snapshot_url, :note,
                        :student_id, :student_name, :class_name, :face_match_confidence,
                        :identity_status, :repeat_count, :last_occurred_at)
                """,
                values,
            )
            row = db.execute("SELECT * FROM events WHERE id = ?", (event.id,)).fetchone()
            return self._row(row), True

    def add_event(self, event: Event) -> None:
        self.record_event(event)

    @staticmethod
    def _row(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["signals"] = json.loads(item["signals"])
        if "repeat_count" not in item or item["repeat_count"] is None:
            item["repeat_count"] = 1
        if "last_occurred_at" not in item or not item["last_occurred_at"]:
            item["last_occurred_at"] = item["occurred_at"]
        return item

    def list_events(
        self, limit: int = 100, camera_id: str | None = None, status: str | None = None
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        values: list[Any] = []
        if camera_id:
            clauses.append("camera_id = ?")
            values.append(camera_id)
        if status:
            clauses.append("status = ?")
            values.append(status)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        values.append(limit)
        with self._connect() as db:
            rows = db.execute(
                f"SELECT * FROM events {where} ORDER BY occurred_at DESC LIMIT ?", values
            ).fetchall()
        return [self._row(row) for row in rows]

    def update_event(self, event_id: str, status: str, note: str | None) -> dict[str, Any] | None:
        with self._lock, self._connect() as db:
            db.execute(
                "UPDATE events SET status = ?, note = ? WHERE id = ?", (status, note, event_id)
            )
            row = db.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
        return self._row(row) if row else None

    def update_event_identity(
        self, event_id: str, student_id: str | None, identity_status: str
    ) -> dict[str, Any] | None:
        with self._lock, self._connect() as db:
            student = None
            if student_id:
                student = db.execute(
                    "SELECT id, full_name, class_name FROM students WHERE id = ? AND active = 1",
                    (student_id,),
                ).fetchone()
                if not student:
                    return None
            db.execute(
                """UPDATE events SET student_id = ?, student_name = ?, class_name = ?,
                   identity_status = ? WHERE id = ?""",
                (
                    student["id"] if student else None,
                    student["full_name"] if student else None,
                    student["class_name"] if student else None,
                    identity_status,
                    event_id,
                ),
            )
            row = db.execute("SELECT * FROM events WHERE id = ?", (event_id,)).fetchone()
        return self._row(row) if row else None

    @staticmethod
    def _student_row(row: sqlite3.Row, include_embedding: bool = False) -> dict[str, Any]:
        item = dict(row)
        item["active"] = bool(item["active"])
        if include_embedding:
            item["face_embedding"] = json.loads(item["face_embedding"])
        else:
            item.pop("face_embedding", None)
        return item

    def list_students(self, include_embedding: bool = False) -> list[dict[str, Any]]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM students ORDER BY class_name, full_name"
            ).fetchall()
        return [self._student_row(row, include_embedding) for row in rows]

    def get_student(self, student_id: str) -> dict[str, Any] | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
        return self._student_row(row) if row else None

    def add_student(self, student: dict[str, Any]) -> dict[str, Any]:
        values = dict(student)
        values["face_embedding"] = json.dumps(values["face_embedding"])
        values["active"] = int(values.get("active", True))
        with self._lock, self._connect() as db:
            db.execute(
                """INSERT INTO students
                   (id, student_code, full_name, class_name, face_image_url, face_embedding,
                    consent_at, active, created_at)
                   VALUES (:id, :student_code, :full_name, :class_name, :face_image_url,
                           :face_embedding, :consent_at, :active, :created_at)""",
                values,
            )
            row = db.execute("SELECT * FROM students WHERE id = ?", (values["id"],)).fetchone()
        return self._student_row(row)

    def delete_student(self, student_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as db:
            row = db.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()
            if row:
                db.execute("DELETE FROM students WHERE id = ?", (student_id,))
                db.execute(
                    """UPDATE events SET student_id = NULL, student_name = NULL, class_name = NULL,
                       identity_status = 'rejected' WHERE student_id = ?""",
                    (student_id,),
                )
        return self._student_row(row) if row else None

    def stats_today(self) -> dict[str, float | int]:
        start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        with self._connect() as db:
            row = db.execute(
                """SELECT COUNT(*) total,
                          SUM(CASE WHEN severity = 'high' THEN 1 ELSE 0 END) high,
                          COALESCE(AVG(score), 0) avg_score
                   FROM events WHERE occurred_at >= ?""",
                (start.isoformat(),),
            ).fetchone()
        return {"total": row["total"], "high": row["high"] or 0, "avg_score": row["avg_score"]}

    def purge(self, retention_days: int) -> int:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=retention_days)).isoformat()
        with self._lock, self._connect() as db:
            cursor = db.execute("DELETE FROM events WHERE occurred_at < ?", (cutoff,))
            return cursor.rowcount

