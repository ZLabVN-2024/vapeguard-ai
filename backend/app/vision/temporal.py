from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass
from enum import StrEnum
from statistics import fmean


def top_quartile_mean(values: list[float]) -> float:
    """Keep intermittent small-object detections without trusting one lucky frame."""
    if not values:
        return 0.0
    count = max(2, (len(values) + 3) // 4)
    selected = sorted(values, reverse=True)[:count]
    return fmean(selected)


class ActionState(StrEnum):
    IDLE = "idle"
    APPROACHING = "approaching_mouth"
    AT_MOUTH = "held_at_mouth"
    LOWERING = "lowering_hand"
    COOLDOWN = "cooldown"


@dataclass(slots=True)
class Evidence:
    timestamp: float
    device: float
    hand_mouth: float
    smoke: float
    conflict: float
    wrist_distance: float


@dataclass(slots=True)
class Decision:
    track_id: int
    state: ActionState
    score: float
    confirmed: bool
    device: float
    hand_mouth: float
    smoke: float
    temporal: float
    conflict: float


class TrackTimeline:
    """Interpretable state machine over a sliding window; no single-frame alert."""

    def __init__(self, window_seconds: float = 8.0, min_event_seconds: float = 1.2) -> None:
        self.window_seconds = window_seconds
        self.min_event_seconds = min_event_seconds
        self.samples: deque[Evidence] = deque()
        self.state = ActionState.IDLE
        self.state_since = 0.0
        self.last_event_at = -1e9

    def _transition(self, state: ActionState, now: float) -> None:
        if state != self.state:
            self.state = state
            self.state_since = now

    def update(self, sample: Evidence, threshold: float) -> Decision:
        if self.samples and sample.timestamp < self.samples[-1].timestamp:
            self.samples.clear()
            self.state = ActionState.IDLE
            self.state_since = sample.timestamp
            self.last_event_at = -1e9

        self.samples.append(sample)
        while self.samples and sample.timestamp - self.samples[0].timestamp > self.window_seconds:
            self.samples.popleft()

        recent = [s for s in self.samples if sample.timestamp - s.timestamp <= 1.2]
        immediate = [s for s in self.samples if sample.timestamp - s.timestamp <= 0.6]
        hand = fmean(s.hand_mouth for s in recent)
        device = max((s.device for s in recent), default=0.0)
        smoke = max((s.smoke for s in recent), default=0.0)
        conflict = max((s.conflict for s in recent), default=0.0)

        current_hand = fmean(s.hand_mouth for s in immediate)
        current_device = max((s.device for s in immediate), default=0.0)
        current_smoke = max((s.smoke for s in immediate), default=0.0)

        distances = [s.wrist_distance for s in recent if s.wrist_distance < 9]
        near_mouth_now = bool(distances and distances[-1] <= 0.32)
        approaching = (
            len(distances) >= 2
            and distances[-1] <= 0.32
            and distances[-1] < distances[0] - 0.03
        )
        lowering = len(distances) >= 2 and distances[-1] > 0.34

        if self.state == ActionState.IDLE:
            if near_mouth_now and (device > 0.55 or (approaching and hand > 0.48)):
                self._transition(ActionState.APPROACHING, sample.timestamp)
        elif self.state == ActionState.APPROACHING:
            if near_mouth_now and hand > 0.50 and device > 0.55:
                self._transition(ActionState.AT_MOUTH, sample.timestamp)
            elif not near_mouth_now or (sample.timestamp - self.state_since > 1.2 and device < 0.50):
                self._transition(ActionState.IDLE, sample.timestamp)
        elif self.state == ActionState.AT_MOUTH:
            if lowering or not near_mouth_now:
                self._transition(ActionState.LOWERING, sample.timestamp)
            elif sample.timestamp - self.state_since > 2.5 and current_device < 0.45:
                self._transition(ActionState.IDLE, sample.timestamp)
        elif self.state == ActionState.LOWERING:
            if sample.timestamp - self.state_since > 0.4 or current_hand < 0.30:
                self._transition(ActionState.IDLE, sample.timestamp)
        elif self.state == ActionState.COOLDOWN:
            if not near_mouth_now and current_smoke < 0.40 and sample.timestamp - self.last_event_at > 1.5:
                self._transition(ActionState.IDLE, sample.timestamp)
            elif sample.timestamp - self.last_event_at > 16.0:
                self._transition(ActionState.IDLE, sample.timestamp)

        active = [s for s in self.samples if sample.timestamp - s.timestamp <= 2.6]
        positive_Span = [s for s in active if s.device > 0.50 or s.smoke > 0.50]
        duration = (
            positive_Span[-1].timestamp - positive_Span[0].timestamp
            if len(positive_Span) > 1
            else (active[-1].timestamp - active[0].timestamp if len(active) > 1 else 0.0)
        )
        hand_mean = top_quartile_mean([s.hand_mouth for s in active])
        device_values = [s.device for s in active]
        device_mean = top_quartile_mean(device_values)
        smoke_mean = top_quartile_mean([s.smoke for s in active])
        conflict_mean = top_quartile_mean([s.conflict for s in active])
        temporal = min(1.0, duration / 1.5) * (
            1.0 if self.state in {ActionState.AT_MOUTH, ActionState.LOWERING, ActionState.COOLDOWN} else 0.45
        )

        raw_score = (
            0.48 * device_mean
            + 0.28 * hand_mean
            + 0.16 * temporal
            + 0.12 * smoke_mean
            - 0.40 * conflict_mean
        )
        # If the person has lowered their hand and no device/smoke is currently present, decay score immediately
        if current_device < 0.45 and current_smoke < 0.45 and not near_mouth_now:
            raw_score = min(raw_score * 0.25, 0.18)
        elif current_device < 0.45 and current_smoke < 0.45:
            raw_score = min(raw_score * 0.45, 0.32)

        # Persistence gate: one or two lucky device frames (pen, finger on chin) must not raise
        # "Nghi van". Require sustained device or vapor evidence across the 2.6s window.
        recent_device_hits = sum(s.device > 0.55 for s in recent)
        if (device_mean < 0.55 or recent_device_hits < 2) and smoke_mean < 0.55:
            raw_score = min(raw_score, 0.40)

        score = max(0.0, min(1.0, raw_score))
        sequence_ok = self.state in {ActionState.AT_MOUTH, ActionState.APPROACHING}
        device_hits = sum(value > 0.55 for value in device_values)
        # Require active device or dense vapor at mouth RIGHT NOW to confirm
        active_now = (current_device > 0.56 and current_hand > 0.48) or (
            current_smoke > 0.65 and device_mean > 0.55
        )
        evidence_ok = active_now and device_mean > 0.56 and device_hits >= 2 and hand_mean > 0.46
        confirmed = (
            sequence_ok
            and evidence_ok
            and duration >= self.min_event_seconds
            and score >= threshold
            and sample.timestamp - self.last_event_at > 14.0
        )
        if confirmed:
            self.last_event_at = sample.timestamp
            self._transition(ActionState.COOLDOWN, sample.timestamp)

        return Decision(
            track_id=-1,
            state=self.state,
            score=score,
            confirmed=confirmed,
            device=device_mean if active_now else current_device,
            hand_mouth=hand_mean if near_mouth_now else current_hand,
            smoke=smoke_mean,
            temporal=temporal,
            conflict=conflict_mean,
        )


class TemporalAnalyzer:
    def __init__(self) -> None:
        self._tracks: dict[int, TrackTimeline] = defaultdict(TrackTimeline)
        self._last_seen: dict[int, float] = {}

    def update(self, track_id: int, evidence: Evidence, threshold: float) -> Decision:
        self._last_seen[track_id] = evidence.timestamp
        decision = self._tracks[track_id].update(evidence, threshold)
        decision.track_id = track_id
        stale = [tid for tid, seen in self._last_seen.items() if evidence.timestamp - seen > 20]
        for tid in stale:
            self._last_seen.pop(tid, None)
            self._tracks.pop(tid, None)
        return decision

