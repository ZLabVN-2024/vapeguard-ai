from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

from ..config import Settings
from .geometry import (
    BBox,
    Detection,
    Point,
    box_iou,
    confidence_from_distance,
    normalized_distance,
    point_in_box,
)
from .temporal import Decision, Evidence, TemporalAnalyzer


DEVICE_TERMS = (
    "vape",
    "pod",
    "electronic cigarette",
    "e-cigarette",
    "ecig",
    "cigarette",
    "tobacco",
)
SMOKE_TERMS = ("smoke", "vapor", "vapour", "cloud")
CONFLICT_TERMS = ("bottle", "cup", "cell phone")
# A cigarette/pod is ~8-12 cm, i.e. well under the shoulder width (~40 cm). Boxes larger than
# this fraction of the person's body scale are arms, collars or pillar edges, not devices.
DEVICE_MAX_REL_SIZE = 0.60
DEVICE_MAX_ABS_SIZE = 165.0
# Near-field ROIs (webcam / close CCTV) keep the original strict confidence gate.
NEAR_FIELD_MIN_CONF = 0.56
# Far-field CCTV: the device is only a few pixels wide and the ROI is upscaled heavily, so the
# detector is out of its training domain and its confidences are systematically compressed.
# Raw scores in [FAR_FIELD_LOW, FAR_FIELD_HIGH] are mapped onto the evidence range the temporal
# analyzer expects (0.56-0.95); the temporal gate then demands repeated hits before alerting.
FAR_FIELD_UPSCALE = 1.8
FAR_FIELD_LOW = 0.30
FAR_FIELD_HIGH = 0.70
MAX_ROIS_PER_FRAME = 4
GPU_INFERENCE_LOCK = threading.RLock()
_MODEL_CACHE: dict[tuple[str, str], Any] = {}


@dataclass(slots=True)
class PersonPose:
    track_id: int
    bbox: BBox
    mouth: Point
    wrists: list[Point]
    keypoint_conf: float
    # Body scale in pixels (shoulder width, floored by a fraction of box height) for size priors
    scale: float = 0.0


def calibrate_device_confidence(confidence: float, roi_upscale: float) -> float:
    """Map raw detector confidence onto temporal evidence; 0.0 means rejected."""
    if roi_upscale < FAR_FIELD_UPSCALE:
        return confidence if confidence >= NEAR_FIELD_MIN_CONF else 0.0
    if confidence < FAR_FIELD_LOW:
        return 0.0
    ratio = (confidence - FAR_FIELD_LOW) / (FAR_FIELD_HIGH - FAR_FIELD_LOW)
    return min(0.99, 0.56 + 0.39 * ratio)


class _PoseTracker:
    """Stable per-camera upper-body tracker that tolerates frame skipping."""

    def __init__(self) -> None:
        self._next_id = 1
        self._tracks: dict[int, tuple[BBox, Point, float]] = {}

    def assign(self, raw_poses: list[PersonPose], now: float) -> list[PersonPose]:
        stale = [tid for tid, (_, _, ts) in self._tracks.items() if now - ts > 2.5]
        for tid in stale:
            self._tracks.pop(tid, None)

        used_tracks: set[int] = set()
        assigned: list[PersonPose] = []
        # Sort left-to-right for deterministic ID assignment on first frame
        for pose in sorted(raw_poses, key=lambda p: p.bbox[0]):
            best_tid: int | None = None
            best_score = -1.0
            for tid, (prev_box, prev_mouth, _) in self._tracks.items():
                if tid in used_tracks:
                    continue
                iou = box_iou(pose.bbox, prev_box)
                mouth_dist = normalized_distance(pose.mouth, prev_mouth, pose.bbox)
                score = iou + max(0.0, 0.55 - mouth_dist)
                if (iou >= 0.15 or mouth_dist <= 0.45) and score > best_score:
                    best_score = score
                    best_tid = tid
            if best_tid is None:
                best_tid = self._next_id
                self._next_id += 1
            used_tracks.add(best_tid)
            self._tracks[best_tid] = (pose.bbox, pose.mouth, now)
            assigned.append(
                PersonPose(
                    track_id=best_tid,
                    bbox=pose.bbox,
                    mouth=pose.mouth,
                    wrists=pose.wrists,
                    keypoint_conf=pose.keypoint_conf,
                    scale=pose.scale,
                )
            )
        return assigned


def _get_cached_model(model_path: str, target_device: str) -> Any:
    key = (model_path, target_device)
    with GPU_INFERENCE_LOCK:
        if key not in _MODEL_CACHE:
            from ultralytics import YOLO

            model = YOLO(model_path)
            model.to(target_device)
            _MODEL_CACHE[key] = model
        return _MODEL_CACHE[key]


class VisionEngine:
    """One engine per camera so tracker and temporal state never leak between streams."""

    def __init__(self, settings: Settings) -> None:
        import torch

        if settings.require_cuda and not torch.cuda.is_available():
            raise RuntimeError("CUDA bat buoc nhung torch.cuda.is_available() = False")
        self.use_cuda = torch.cuda.is_available() and settings.device.lower() != "cpu"
        self.device = settings.device if self.use_cuda else "cpu"
        self.use_half = self.use_cuda and settings.inference_half
        if self.use_cuda:
            # Fixed-size camera frames benefit from cuDNN autotuning. TF32 speeds up
            # supported NVIDIA cards while FP16 is used by Ultralytics inference.
            torch.backends.cudnn.benchmark = True
            torch.backends.cuda.matmul.allow_tf32 = True
            torch.backends.cudnn.allow_tf32 = True
        if not self.use_cuda:
            torch.set_num_threads(max(1, settings.cpu_threads))
        self.pose_imgsz = min(settings.inference_imgsz, 640 if self.use_cuda else 480)
        # ROIs are sized to the person (max 320 px), so small far-field subjects get upscaled
        # to the scale the ROI detector was trained on while near-field crops stay unchanged
        self.roi_imgsz = 384 if self.use_cuda else 320
        # Low raw gate: per-ROI calibration and the temporal analyzer do the real filtering
        self.conf = min(settings.detection_conf, FAR_FIELD_LOW)
        self.temporal = TemporalAnalyzer()
        self.pose_tracker = _PoseTracker()
        self.frame_index = 0
        self.last_detections: list[Detection] = []
        self.last_poses: list[PersonPose] = []
        self.last_decisions: list[Decision] = []
        self.best_evidence_crops: dict[int, tuple[float, np.ndarray]] = {}
        self.last_raw_frame: np.ndarray | None = None

        target = f"cuda:{self.device}" if self.use_cuda else "cpu"
        custom_path = settings.path(settings.model_path)
        detector_path = str(custom_path) if custom_path.exists() else str(settings.path("models/vape_best.pt"))
        self.detector = _get_cached_model(detector_path, target)
        self.pose = _get_cached_model(str(settings.path(settings.pose_model)), target)
        self.zero_shot = False

    @staticmethod
    def _boxes(
        result: Any, offset_x: int = 0, offset_y: int = 0, roi_upscale: float = 1.0
    ) -> list[Detection]:
        output: list[Detection] = []
        if result.boxes is None:
            return output
        names = result.names
        xyxy = result.boxes.xyxy.detach().cpu().numpy()
        confs = result.boxes.conf.detach().cpu().numpy()
        classes = result.boxes.cls.detach().cpu().numpy().astype(int)
        for box, confidence, class_id in zip(xyxy, confs, classes, strict=False):
            x1, y1, x2, y2 = (
                float(box[0] + offset_x),
                float(box[1] + offset_y),
                float(box[2] + offset_x),
                float(box[3] + offset_y),
            )
            label = str(names[class_id]).lower()
            conf_val = float(confidence)
            if any(term in label for term in DEVICE_TERMS):
                if max(x2 - x1, y2 - y1) > DEVICE_MAX_ABS_SIZE:
                    continue
                conf_val = calibrate_device_confidence(conf_val, roi_upscale)
                if conf_val <= 0.0:
                    continue
            output.append(
                Detection(
                    label=label,
                    confidence=conf_val,
                    bbox=(x1, y1, x2, y2),
                )
            )
        return output

    @staticmethod
    def _raw_poses(result: Any, frame_w: int, frame_h: int) -> list[PersonPose]:
        if result.boxes is None or result.keypoints is None:
            return []
        boxes = result.boxes.xyxy.detach().cpu().numpy()
        points = result.keypoints.xy.detach().cpu().numpy()
        confs = result.keypoints.conf
        point_confs = confs.detach().cpu().numpy() if confs is not None else np.ones(points.shape[:2])
        min_height = max(100.0, frame_h * 0.16)
        poses: list[PersonPose] = []
        for idx, (box, kp, kc) in enumerate(zip(boxes, points, point_confs, strict=False)):
            if len(kp) < 11:
                continue
            box_h = float(box[3] - box[1])
            if box_h < min_height:
                continue
            if kc[0] < 0.25 and max(kc[5], kc[6]) < 0.30:
                continue
            nose = kp[0]
            if float(nose[0]) <= 1.0 and float(nose[1]) <= 1.0:
                nose = np.array([(box[0] + box[2]) / 2.0, box[1] + 0.18 * box_h], dtype=float)
            valid_shoulders = [kp[i][1] for i in (5, 6) if kc[i] > 0.15 and kp[i][1] > 1.0]
            shoulders_y = float(np.mean(valid_shoulders)) if valid_shoulders else float(nose[1] + 0.25 * box_h)
            head_shoulder_span = max(shoulders_y - float(nose[1]), 24.0)
            mouth = (float(nose[0]), float(nose[1] + 0.24 * head_shoulder_span))

            wrists: list[Point] = []
            for elbow_idx, wrist_idx in ((7, 9), (8, 10)):
                wx, wy = float(kp[wrist_idx][0]), float(kp[wrist_idx][1])
                if kc[wrist_idx] > 0.14 and (wx > 1.0 or wy > 1.0):
                    wrists.append((wx, wy))
                    ex, ey = float(kp[elbow_idx][0]), float(kp[elbow_idx][1])
                    if kc[elbow_idx] > 0.14 and (ex > 1.0 or ey > 1.0):
                        wrists.append((wx + 0.24 * (wx - ex), wy + 0.24 * (wy - ey)))

            active_wrist_conf = float(max(kc[9], kc[10]))
            base_conf = float(np.mean([kc[0], max(kc[5], kc[6]), max(active_wrist_conf, 0.52)]))
            shoulder_width = 0.0
            if kc[5] > 0.30 and kc[6] > 0.30:
                shoulder_width = float(np.hypot(*(kp[5] - kp[6])))
            poses.append(
                PersonPose(
                    track_id=idx,
                    bbox=tuple(float(v) for v in box),
                    mouth=mouth,
                    wrists=wrists,
                    keypoint_conf=max(0.55, min(1.0, base_conf)),
                    scale=max(shoulder_width, 0.22 * box_h),
                )
            )
        return poses

    @staticmethod
    def _device_owners(detections: list[Detection], poses: list[PersonPose]) -> list[int | None]:
        """Give each device to the one person whose mouth/hand is closest.

        In crowds the person standing behind overlaps the smoker's box; without exclusive
        ownership the same cigarette would raise an alert on both students.
        """
        owners: list[int | None] = []
        for det in detections:
            best_tid: int | None = None
            best_dist = float("inf")
            for person in poses:
                anchors = [person.mouth, *person.wrists]
                dist = min(normalized_distance(det.center, a, person.bbox) for a in anchors)
                if dist < best_dist:
                    best_dist = dist
                    best_tid = person.track_id
            owners.append(best_tid)
        return owners

    @staticmethod
    def _roi_size(person: PersonPose) -> int:
        """Square ROI covering head and hands, proportional to the person.

        Near subjects keep the 320 px window the detector was tuned on; far CCTV subjects get a
        tighter window that the detector input then upscales, so a 2x10 px cigarette is visible.
        """
        box_h = float(person.bbox[3] - person.bbox[1])
        return int(round(max(96.0, min(0.70 * box_h, 320.0))))

    @staticmethod
    def _roi_window(person: PersonPose, frame_w: int, frame_h: int, size: int = 320) -> tuple[int, int, int, int]:
        mx, my = person.mouth
        cx, cy = mx, my
        if person.wrists:
            closest = min(person.wrists, key=lambda w: (w[0] - mx) ** 2 + (w[1] - my) ** 2)
            dist = ((closest[0] - mx) ** 2 + (closest[1] - my) ** 2) ** 0.5
            bh = max(float(person.bbox[3] - person.bbox[1]), 1.0)
            if dist / bh < 0.48:
                cx = 0.68 * mx + 0.32 * closest[0]
                cy = 0.68 * my + 0.32 * closest[1]
        crop_w = min(size, frame_w)
        crop_h = min(size, frame_h)
        x1 = int(round(cx - crop_w / 2))
        y1 = int(round(cy - crop_h / 2))
        x1 = max(0, min(frame_w - crop_w, x1))
        y1 = max(0, min(frame_h - crop_h, y1))
        return x1, y1, x1 + crop_w, y1 + crop_h

    def process(
        self, frame: np.ndarray, threshold: float, timestamp: float | None = None
    ) -> tuple[np.ndarray, list[Decision]]:
        self.frame_index += 1
        now = time.monotonic() if timestamp is None else timestamp
        frame_h, frame_w = frame.shape[:2]

        with GPU_INFERENCE_LOCK:
            pose_result = self.pose.predict(
                frame,
                device=self.device,
                imgsz=self.pose_imgsz,
                conf=0.35,
                half=self.use_half,
                verbose=False,
            )[0]

        raw_poses = self._raw_poses(pose_result, frame_w, frame_h)
        poses = self.pose_tracker.assign(raw_poses, now)

        detections: list[Detection] = []
        if poses:
            rois: list[np.ndarray] = []
            offsets: list[tuple[int, int, float]] = []
            roi_candidates = sorted(
                poses,
                key=lambda p: min(
                    (normalized_distance(w, p.mouth, p.bbox) for w in p.wrists),
                    default=0.60,
                ),
            )[:MAX_ROIS_PER_FRAME]
            for person in roi_candidates:
                rx1, ry1, rx2, ry2 = self._roi_window(
                    person, frame_w, frame_h, size=self._roi_size(person)
                )
                rois.append(frame[ry1:ry2, rx1:rx2])
                offsets.append((rx1, ry1, self.roi_imgsz / max(1, rx2 - rx1, ry2 - ry1)))
            with GPU_INFERENCE_LOCK:
                roi_results = self.detector.predict(
                    rois,
                    device=self.device,
                    imgsz=self.roi_imgsz,
                    conf=self.conf,
                    half=self.use_half,
                    verbose=False,
                )
            for res, (ox, oy, upscale) in zip(roi_results, offsets, strict=False):
                detections.extend(self._boxes(res, offset_x=ox, offset_y=oy, roi_upscale=upscale))

        device_detections = [d for d in detections if any(term in d.label for term in DEVICE_TERMS)]
        smoke_detections = [d for d in detections if any(term in d.label for term in SMOKE_TERMS)]
        decisions: list[Decision] = []
        verified_detections: list[Detection] = []
        self.last_raw_frame = frame.copy()
        device_owner = self._device_owners(device_detections, poses)

        for person in poses:
            if person.wrists:
                wrist_distances = [normalized_distance(w, person.mouth, person.bbox) for w in person.wrists]
                wrist_distance = min(wrist_distances)
            else:
                wrist_distance = 0.52
            hand_score = confidence_from_distance(wrist_distance, near=0.10, far=0.36) * person.keypoint_conf

            # Biomechanical filter: if wrists are visible and lowered (>0.33), a handheld device cannot float at the mouth
            hand_eligible = bool(person.wrists) and wrist_distance <= 0.33
            max_device_size = DEVICE_MAX_REL_SIZE * person.scale
            nearby_devices = [
                d
                for index, d in enumerate(device_detections)
                if device_owner[index] == person.track_id
                and point_in_box(d.center, person.bbox, margin=0.20)
                and max(d.bbox[2] - d.bbox[0], d.bbox[3] - d.bbox[1]) <= max_device_size
                and normalized_distance(d.center, person.mouth, person.bbox) < 0.30
                and (hand_eligible or (not person.wrists and d.confidence >= 0.80))
            ]
            nearby_smoke = [
                d
                for d in smoke_detections
                if normalized_distance(d.center, person.mouth, person.bbox) < 0.45
            ]
            verified_detections.extend(nearby_devices)
            verified_detections.extend(nearby_smoke)

            device_score = max((d.confidence for d in nearby_devices), default=0.0)
            smoke_score = max((d.confidence for d in nearby_smoke), default=0.0)
            if nearby_devices and wrist_distance <= 0.33:
                device_mouth_dist = min(
                    normalized_distance(d.center, person.mouth, person.bbox) for d in nearby_devices
                )
                hand_score = max(
                    hand_score,
                    confidence_from_distance(device_mouth_dist, near=0.14, far=0.34)
                    * max(0.88, person.keypoint_conf),
                )
            decision = self.temporal.update(
                person.track_id,
                Evidence(
                    timestamp=now,
                    device=device_score,
                    hand_mouth=hand_score,
                    smoke=smoke_score,
                    conflict=0.0,
                    wrist_distance=wrist_distance,
                ),
                threshold,
            )
            decisions.append(decision)

            person_dets = nearby_devices + nearby_smoke
            if person_dets and (device_score >= 0.58 or smoke_score >= 0.65):
                evidence_quality = device_score * 1.3 + hand_score * 0.6 + smoke_score * 0.4
                prev_q, _ = self.best_evidence_crops.get(person.track_id, (-1.0, frame))
                if evidence_quality >= prev_q * 0.92 or decision.confirmed:
                    focused = self._build_focused_crop(frame, person, person_dets, decision, threshold)
                    self.best_evidence_crops[person.track_id] = (evidence_quality, focused)
                if decision.confirmed:
                    # Reset quality slightly so future distinct events refresh the crop
                    self.best_evidence_crops[person.track_id] = (0.1, self.best_evidence_crops[person.track_id][1])

        self.last_detections = verified_detections
        self.last_poses = poses
        self.last_decisions = decisions

        annotated = frame.copy()
        self._annotate(annotated, verified_detections, poses, decisions, threshold)
        return annotated, decisions

    def annotate_latest(self, frame: np.ndarray, threshold: float = 0.65) -> np.ndarray:
        """Render cached detections on skipped frames so boxes never flicker."""
        annotated = frame.copy()
        if self.last_poses or self.last_detections:
            self._annotate(annotated, self.last_detections, self.last_poses, self.last_decisions, threshold)
        return annotated

    def get_evidence_image(self, track_id: int, fallback_frame: np.ndarray) -> np.ndarray:
        """Return a tightly focused evidence image centered on the violating subject."""
        if track_id in self.best_evidence_crops:
            return self.best_evidence_crops[track_id][1]
        raw = self.last_raw_frame if self.last_raw_frame is not None else fallback_frame
        target_pose = next((p for p in self.last_poses if p.track_id == track_id), None)
        if target_pose is None and self.last_poses:
            target_pose = max(
                self.last_poses,
                key=lambda p: next((d.score for d in self.last_decisions if d.track_id == p.track_id), 0.0),
            )
        if target_pose is not None:
            decision = next((d for d in self.last_decisions if d.track_id == target_pose.track_id), None)
            dets = [
                d
                for d in self.last_detections
                if point_in_box(d.center, target_pose.bbox, margin=0.35)
            ]
            return self._build_focused_crop(raw, target_pose, dets, decision, 0.65)
        return fallback_frame

    @classmethod
    def _build_focused_crop(
        cls,
        raw_frame: np.ndarray,
        person: PersonPose,
        person_detections: list[Detection],
        decision: Decision | None,
        threshold: float = 0.65,
    ) -> np.ndarray:
        """Crop around the target person only (head, hand, upper body, and device/smoke box)."""
        fh, fw = raw_frame.shape[:2]
        px1, py1, px2, py2 = person.bbox
        bw = max(120.0, px2 - px1)
        bh = max(160.0, py2 - py1)

        # Focus on the upper 82% of the body + generous padding around head/hand
        cx1 = int(max(0, round(px1 - 0.24 * bw)))
        cy1 = int(max(0, round(py1 - 0.16 * bh)))
        cx2 = int(min(fw, round(px2 + 0.24 * bw)))
        cy2 = int(min(fh, round(py1 + min(bh * 0.90, bw * 1.35))))

        # Ensure a minimum crop size of 360x360
        if cx2 - cx1 < 360:
            pad = (360 - (cx2 - cx1)) // 2
            cx1 = max(0, cx1 - pad)
            cx2 = min(fw, cx2 + pad)
        if cy2 - cy1 < 360:
            pad = (360 - (cy2 - cy1)) // 2
            cy1 = max(0, cy1 - pad)
            cy2 = min(fh, cy2 + pad)

        canvas = raw_frame.copy()
        # Draw only this subject's detections and bounding box on the crop
        for det in person_detections:
            dx1, dy1, dx2, dy2 = map(int, det.bbox)
            if "cigarette" in det.label:
                d_color = (45, 148, 255)
            elif any(t in det.label for t in DEVICE_TERMS):
                d_color = (61, 214, 140)
            else:
                d_color = (255, 185, 75)
            cv2.rectangle(canvas, (dx1, dy1), (dx2, dy2), d_color, 2)
            cv2.putText(
                canvas,
                f"{det.label} {det.confidence:.2f}",
                (dx1, max(cy1 + 24, dy1 - 8)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.56,
                d_color,
                2,
                cv2.LINE_AA,
            )

        bx1, by1, bx2, by2 = map(int, person.bbox)
        cv2.rectangle(canvas, (bx1, by1), (bx2, by2), (45, 65, 245), 2)
        cv2.circle(canvas, tuple(map(int, person.mouth)), 4, (255, 255, 255), -1)

        cropped = canvas[cy1:cy2, cx1:cx2].copy()
        ch, cw = cropped.shape[:2]
        target_h = 520
        scale = target_h / max(1, ch)
        target_w = max(380, int(round(cw * scale)))
        resized = cv2.resize(cropped, (target_w, target_h), interpolation=cv2.INTER_LINEAR)

        score_val = decision.score if decision else 0.0
        det_label = person_detections[0].label.upper() if person_detections else "VI PHAM"
        cv2.rectangle(resized, (0, 0), (target_w, 40), (15, 23, 42), -1)
        cv2.putText(
            resized,
            f"DOI TUONG ID {person.track_id} | {det_label} | {score_val:.0%}",
            (14, 27),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.60,
            (85, 105, 255),
            2,
            cv2.LINE_AA,
        )
        return resized

    @staticmethod
    def _annotate(
        frame: np.ndarray,
        detections: list[Detection],
        poses: list[PersonPose],
        decisions: list[Decision],
        threshold: float = 0.65,
    ) -> None:
        decision_map = {d.track_id: d for d in decisions}
        for detection in detections:
            x1, y1, x2, y2 = map(int, detection.bbox)
            if "cigarette" in detection.label:
                color = (45, 148, 255)
            elif any(t in detection.label for t in DEVICE_TERMS):
                color = (61, 214, 140)
            else:
                color = (255, 185, 75)
            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
            cv2.putText(
                frame,
                f"{detection.label} {detection.confidence:.2f}",
                (x1, max(20, y1 - 7)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.52,
                color,
                2,
                cv2.LINE_AA,
            )
        for pose in poses:
            x1, y1, x2, y2 = map(int, pose.bbox)
            decision = decision_map.get(pose.track_id)
            score = decision.score if decision else 0.0
            is_violation = score >= threshold or (decision is not None and decision.confirmed)
            is_suspect = not is_violation and score >= 0.46

            if is_violation:
                color = (45, 65, 245)
                thickness = 2
                label_text = f"ID {pose.track_id} | PHAT HIEN VI PHAM {score:.0%}"
                cv2.circle(frame, tuple(map(int, pose.mouth)), 5, (255, 255, 255), -1)
            elif is_suspect:
                color = (35, 190, 255)
                thickness = 2
                label_text = f"ID {pose.track_id} | Nghi van {score:.0%}"
                cv2.circle(frame, tuple(map(int, pose.mouth)), 4, (255, 255, 255), -1)
            else:
                color = (110, 185, 120)
                thickness = 1
                label_text = f"ID {pose.track_id} | Binh thuong"

            cv2.rectangle(frame, (x1, y1), (x2, y2), color, thickness)
            cv2.putText(
                frame,
                label_text,
                (x1, max(20, y1 - 8)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.52,
                color,
                2 if (is_violation or is_suspect) else 1,
                cv2.LINE_AA,
            )
