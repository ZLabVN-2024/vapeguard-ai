#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import get_settings  # noqa: E402
from app.vision.engine import VisionEngine  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the complete VapeGuard temporal pipeline on a video")
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "runs/vapeguard/demo/output_annotated.mp4")
    parser.add_argument("--report", type=Path, default=ROOT / "runs/vapeguard/demo/report.json")
    parser.add_argument("--threshold", type=float, default=0.60)
    parser.add_argument("--evidence-dir", type=Path, default=None, help="Save evidence crop per event")
    parser.add_argument(
        "--every", type=int, default=1, help="Analyse every N-th frame, like camera process_every_n"
    )
    args = parser.parse_args()

    capture = cv2.VideoCapture(str(args.source))
    if not capture.isOpened():
        raise SystemExit(f"Khong the mo video: {args.source}")
    fps = capture.get(cv2.CAP_PROP_FPS) or 25.0
    width = int(capture.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(capture.get(cv2.CAP_PROP_FRAME_HEIGHT))
    frame_total = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(
        str(args.output), cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height)
    )
    if not writer.isOpened():
        raise SystemExit("Khong the tao video output bang codec mp4v")

    engine = VisionEngine(get_settings())
    frame_index = 0
    max_score = 0.0
    max_device = 0.0
    max_hand_mouth = 0.0
    max_smoke = 0.0
    confirmed_events: list[dict] = []
    timeline: list[dict] = []
    previous_states: dict[int, str] = {}
    active = None

    try:
        while True:
            ok, frame = capture.read()
            if not ok:
                break
            timestamp = frame_index / fps
            if frame_index % max(1, args.every):
                # Skipped frames reuse the last analysis so boxes and banner never flicker
                annotated = engine.annotate_latest(frame, args.threshold)
            else:
                annotated, decisions = engine.process(frame, args.threshold, timestamp=timestamp)
                active = max(decisions, key=lambda item: item.score, default=None)
                if active:
                    max_score = max(max_score, active.score)
                    max_device = max(max_device, active.device)
                    max_hand_mouth = max(max_hand_mouth, active.hand_mouth)
                    max_smoke = max(max_smoke, active.smoke)
                # Every track is logged: two people can be confirmed in the same frame
                for decision in decisions:
                    state = str(decision.state)
                    if previous_states.get(decision.track_id) == state and not decision.confirmed:
                        continue
                    entry = {
                        "time_seconds": round(timestamp, 2),
                        "frame": frame_index,
                        "track_id": decision.track_id,
                        "state": state,
                        "score": round(decision.score, 4),
                        "device": round(decision.device, 4),
                        "hand_mouth": round(decision.hand_mouth, 4),
                        "smoke": round(decision.smoke, 4),
                        "temporal": round(decision.temporal, 4),
                        "confirmed": decision.confirmed,
                        "person_bbox": next(
                            ([round(v) for v in p.bbox] for p in engine.last_poses if p.track_id == decision.track_id),
                            None,
                        ),
                    }
                    timeline.append(entry)
                    if decision.confirmed:
                        confirmed_events.append(entry)
                        if args.evidence_dir:
                            args.evidence_dir.mkdir(parents=True, exist_ok=True)
                            cv2.imwrite(
                                str(args.evidence_dir / f"event_{timestamp:06.1f}s_id{decision.track_id}.jpg"),
                                engine.get_evidence_image(decision.track_id, frame),
                            )
                    previous_states[decision.track_id] = state

            banner = "VAPEGUARD | KHONG CO CANH BAO"
            color = (48, 190, 120)
            if active:
                banner = f"VAPEGUARD | {str(active.state)} | SCORE {active.score:.0%}"
                color = (50, 198, 255) if not active.confirmed else (45, 73, 240)
            cv2.rectangle(annotated, (0, 0), (width, 54), (12, 20, 34), -1)
            cv2.putText(
                annotated,
                banner,
                (18, 36),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.78,
                color,
                2,
                cv2.LINE_AA,
            )
            writer.write(annotated)
            frame_index += 1
            if frame_index % max(1, int(fps * 2)) == 0:
                print(f"Processed {frame_index}/{frame_total} frames ({timestamp:.1f}s)", flush=True)
    finally:
        capture.release()
        writer.release()

    report = {
        "source": str(args.source.resolve()),
        "output": str(args.output.resolve()),
        "fps": fps,
        "frames": frame_index,
        "duration_seconds": round(frame_index / fps, 2),
        "threshold": args.threshold,
        "every": args.every,
        "model": str(get_settings().path(get_settings().model_path)),
        "max_score": round(max_score, 4),
        "max_device": round(max_device, 4),
        "max_hand_mouth": round(max_hand_mouth, 4),
        "max_smoke": round(max_smoke, 4),
        "confirmed_event_count": len(confirmed_events),
        "confirmed_events": confirmed_events,
        "timeline": timeline,
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
