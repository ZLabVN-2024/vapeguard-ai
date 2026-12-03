from backend.app.vision.geometry import confidence_from_distance, normalized_distance
from backend.app.vision.temporal import Evidence, TemporalAnalyzer


def test_geometry_scores_near_hand_higher():
    box = (0.0, 0.0, 100.0, 200.0)
    assert normalized_distance((50, 20), (50, 40), box) == 0.1
    assert confidence_from_distance(0.08, 0.08, 0.28) == 1.0
    assert confidence_from_distance(0.28, 0.08, 0.28) == 0.0


def test_temporal_requires_device_and_multiple_seconds():
    analyzer = TemporalAnalyzer()
    decisions = []
    for index in range(16):
        decisions.append(
            analyzer.update(
                7,
                Evidence(
                    timestamp=index * 0.2,
                    device=0.92,
                    hand_mouth=0.95,
                    smoke=0.5,
                    conflict=0.0,
                    wrist_distance=0.06,
                ),
                threshold=0.65,
            )
        )
    # A real vape puff at 3–4.5m lasts ~1.1–1.5s, so at least 1.2s of sustained evidence is required
    # (samples 0..5 span 0.0–1.0s and must never confirm).
    assert not any(d.confirmed for d in decisions[:6])
    assert any(d.confirmed for d in decisions)


def test_smoke_alone_never_confirms():
    analyzer = TemporalAnalyzer()
    decisions = [
        analyzer.update(
            2,
            Evidence(i * 0.25, device=0.0, hand_mouth=0.9, smoke=0.99, conflict=0.0, wrist_distance=0.05),
            threshold=0.5,
        )
        for i in range(30)
    ]
    assert not any(d.confirmed for d in decisions)


def test_single_device_frame_never_confirms():
    analyzer = TemporalAnalyzer()
    decisions = [
        analyzer.update(
            4,
            Evidence(
                i * 0.25,
                device=0.95 if i == 4 else 0.0,
                hand_mouth=0.95,
                smoke=0.7,
                conflict=0.0,
                wrist_distance=0.05,
            ),
            threshold=0.55,
        )
        for i in range(30)
    ]
    assert not any(d.confirmed for d in decisions)


def test_bottle_conflict_suppresses_event():
    analyzer = TemporalAnalyzer()
    decisions = [
        analyzer.update(
            3,
            Evidence(i * 0.25, device=0.65, hand_mouth=0.9, smoke=0.1, conflict=0.95, wrist_distance=0.05),
            threshold=0.65,
        )
        for i in range(30)
    ]
    assert not any(d.confirmed for d in decisions)



def test_far_field_confidence_is_calibrated_but_near_field_stays_strict():
    from backend.app.vision.engine import calibrate_device_confidence

    # Near field (ROI barely upscaled): original 0.56 gate, value unchanged
    assert calibrate_device_confidence(0.50, roi_upscale=1.2) == 0.0
    assert calibrate_device_confidence(0.70, roi_upscale=1.2) == 0.70
    # Far field CCTV (tiny subject upscaled ~3x): compressed scores mapped onto evidence range
    assert calibrate_device_confidence(0.25, roi_upscale=3.0) == 0.0
    assert calibrate_device_confidence(0.30, roi_upscale=3.0) == 0.56
    assert 0.94 <= calibrate_device_confidence(0.70, roi_upscale=3.0) <= 0.96


def test_roi_scales_with_person_and_device_goes_to_nearest_person():
    from backend.app.vision.engine import PersonPose, VisionEngine
    from backend.app.vision.geometry import Detection

    far = PersonPose(1, (0, 0, 60, 190), (30, 20), [(32, 30)], 0.9, scale=45)
    near = PersonPose(2, (0, 0, 300, 700), (150, 80), [], 0.9, scale=200)
    assert VisionEngine._roi_size(far) == 133
    assert VisionEngine._roi_size(near) == 320

    smoker = PersonPose(3, (100, 100, 180, 300), (140, 130), [(142, 138)], 0.9, scale=45)
    behind = PersonPose(4, (110, 60, 180, 220), (145, 85), [], 0.9, scale=40)
    cigarette = Detection("cigarette", 0.8, (138, 133, 146, 137))
    assert VisionEngine._device_owners([cigarette], [smoker, behind]) == [3]
