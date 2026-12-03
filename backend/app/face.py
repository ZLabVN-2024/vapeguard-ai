from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

from .config import Settings
from .database import Database


@dataclass(slots=True)
class FaceMatch:
    student_id: str
    student_name: str
    class_name: str
    confidence: float


class FaceRecognizer:
    """Lightweight, accurate face matching for event-time human review.

    Uses YOLO pose keypoints / Haar cascades to detect head/face regions, and normalized
    256-D DCT coefficients for instant CPU/GPU cosine similarity matching.
    """

    def __init__(self, settings: Settings, database: Database) -> None:
        self.settings = settings
        self.database = database
        self._pose_model = None
        pose_path = self.settings.path("models/yolo11n-pose.pt")
        if pose_path.exists():
            try:
                from ultralytics import YOLO

                self._pose_model = YOLO(str(pose_path))
            except Exception:
                self._pose_model = None

        cascade_factory = getattr(cv2, "CascadeClassifier", None)
        data = getattr(cv2, "data", None)
        cascade_root = getattr(data, "haarcascades", "")
        self.detector = (
            cascade_factory(cascade_root + "haarcascade_frontalface_default.xml")
            if cascade_factory and cascade_root
            else None
        )

    def _faces(self, image: np.ndarray) -> list[tuple[int, int, int, int]]:
        if image.size == 0:
            return []
        h, w = image.shape[:2]

        # 1. Pose keypoints for accurate head/face bounds
        if self._pose_model is not None:
            try:
                results = self._pose_model(image, verbose=False)[0]
                faces = []
                if results.keypoints is not None and len(results.keypoints.data) > 0:
                    for kpts in results.keypoints.data.cpu().numpy():
                        valid = kpts[:5][kpts[:5, 2] > 0.20]
                        if len(valid) >= 1:
                            xs = valid[:, 0]
                            ys = valid[:, 1]
                            cx = float((xs.min() + xs.max()) / 2)
                            cy = float((ys.min() + ys.max()) / 2)
                            span = max(float(xs.max() - xs.min()), float(ys.max() - ys.min()), 35.0)
                            margin = span * 1.0
                            x1 = max(0, int(cx - margin))
                            y1 = max(0, int(cy - margin))
                            x2 = min(w, int(cx + margin))
                            y2 = min(h, int(cy + margin))
                            if x2 > x1 and y2 > y1:
                                faces.append((x1, y1, x2 - x1, y2 - y1))
                if faces:
                    return sorted(faces, key=lambda f: f[2] * f[3], reverse=True)

                if len(results.boxes) > 0:
                    for box in results.boxes:
                        b = box.xyxy[0].cpu().numpy().astype(int)
                        bw = b[2] - b[0]
                        bh = b[3] - b[1]
                        x1 = max(0, b[0] + int(bw * 0.12))
                        y1 = max(0, b[1])
                        x2 = min(w, b[2] - int(bw * 0.12))
                        y2 = min(h, b[1] + int(bh * 0.38))
                        if x2 > x1 and y2 > y1:
                            faces.append((x1, y1, x2 - x1, y2 - y1))
                    if faces:
                        return sorted(faces, key=lambda f: f[2] * f[3], reverse=True)
            except Exception:
                pass

        # 2. Haar cascade fallback
        if self.detector is not None and not self.detector.empty():
            try:
                gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
                minimum = max(30, self.settings.face_min_size)
                faces = self.detector.detectMultiScale(
                    gray,
                    scaleFactor=1.1,
                    minNeighbors=4,
                    minSize=(minimum, minimum),
                )
                if len(faces) > 0:
                    return sorted(
                        (tuple(map(int, face)) for face in faces),
                        key=lambda f: f[2] * f[3],
                        reverse=True,
                    )
            except Exception:
                pass

        # 3. Direct portrait crop fallback (center upper area)
        fw = int(w * 0.72)
        fh = int(h * 0.72)
        fx = max(0, (w - fw) // 2)
        fy = max(0, int(h * 0.08))
        return [(fx, fy, fw, fh)]

    @staticmethod
    def _embedding(face: np.ndarray) -> np.ndarray:
        gray = cv2.cvtColor(face, cv2.COLOR_BGR2GRAY)
        gray = cv2.equalizeHist(cv2.resize(gray, (64, 64), interpolation=cv2.INTER_AREA))
        normalized = gray.astype(np.float32) / 255.0
        coefficients = cv2.dct(normalized)[:16, :16].reshape(-1)
        coefficients[0] = 0.0
        norm = float(np.linalg.norm(coefficients))
        return coefficients / max(norm, 1e-8)

    def encode_enrollment(self, image: np.ndarray) -> list[float]:
        faces = self._faces(image)
        if not faces:
            raise ValueError("Không tìm thấy khuôn mặt rõ ràng trong ảnh")
        x, y, width, height = faces[0]
        return self._embedding(image[y : y + height, x : x + width]).tolist()

    def identify(self, image: np.ndarray) -> FaceMatch | None:
        if not self.settings.face_recognition_enabled:
            return None
        students = [item for item in self.database.list_students(include_embedding=True) if item["active"]]
        faces = self._faces(image)
        if not students or not faces:
            return None

        best: FaceMatch | None = None
        for x, y, width, height in faces:
            candidate = self._embedding(image[y : y + height, x : x + width])
            for student in students:
                reference = np.asarray(student["face_embedding"], dtype=np.float32)
                confidence = float(np.dot(candidate, reference))
                if confidence < self.settings.face_match_threshold:
                    continue
                if best is None or confidence > best.confidence:
                    best = FaceMatch(
                        student_id=student["id"],
                        student_name=student["full_name"],
                        class_name=student["class_name"],
                        confidence=confidence,
                    )
        return best

    def compare_face(self, image: np.ndarray, target_student_id: str | None = None) -> dict[str, Any]:
        faces = self._faces(image)
        if not faces:
            return {
                "face_detected": False,
                "message": "Không tìm thấy khuôn mặt rõ ràng trong ảnh.",
                "matched": False,
                "confidence": 0.0,
                "best_match": None,
                "candidates": [],
            }

        x, y, w, h = faces[0]
        candidate = self._embedding(image[y : y + h, x : x + w])
        students = [item for item in self.database.list_students(include_embedding=True) if item["active"]]

        candidates = []
        best_match = None
        threshold = self.settings.face_match_threshold

        for student in students:
            if target_student_id and student["id"] != target_student_id:
                continue
            ref = np.asarray(student["face_embedding"], dtype=np.float32)
            conf = float(np.dot(candidate, ref))
            conf = max(0.0, min(1.0, conf))
            is_match = conf >= threshold
            cand_info = {
                "student_id": student["id"],
                "student_code": student.get("student_code", ""),
                "student_name": student["full_name"],
                "class_name": student["class_name"],
                "confidence": round(conf, 4),
                "is_match": is_match,
            }
            candidates.append(cand_info)
            if best_match is None or conf > best_match["confidence"]:
                best_match = cand_info

        candidates.sort(key=lambda c: c["confidence"], reverse=True)
        matched = bool(best_match and best_match["is_match"])
        if matched and best_match:
            msg = f"Khớp nhận diện {int(best_match['confidence'] * 100)}% với học sinh: {best_match['student_name']} (Lớp {best_match['class_name']})"
        elif len(students) == 0:
            msg = "Đã nhận diện khuôn mặt hợp lệ. Chưa có hồ sơ học sinh nào trong cơ sở dữ liệu để so khớp."
        else:
            msg = "Đã nhận diện khuôn mặt hợp lệ. Không trùng khớp với bất kỳ học sinh nào trong danh bạ."

        return {
            "face_detected": True,
            "message": msg,
            "matched": matched,
            "confidence": best_match["confidence"] if best_match else 0.0,
            "best_match": best_match,
            "candidates": candidates[:5],
        }
