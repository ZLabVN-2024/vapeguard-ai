from __future__ import annotations

import math
from dataclasses import dataclass


Point = tuple[float, float]
BBox = tuple[float, float, float, float]


@dataclass(slots=True)
class Detection:
    label: str
    confidence: float
    bbox: BBox

    @property
    def center(self) -> Point:
        x1, y1, x2, y2 = self.bbox
        return ((x1 + x2) / 2, (y1 + y2) / 2)


def distance(a: Point, b: Point) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def point_in_box(point: Point, box: BBox, margin: float = 0.0) -> bool:
    x1, y1, x2, y2 = box
    width, height = x2 - x1, y2 - y1
    return (
        x1 - width * margin <= point[0] <= x2 + width * margin
        and y1 - height * margin <= point[1] <= y2 + height * margin
    )


def normalized_distance(a: Point, b: Point, person_box: BBox) -> float:
    height = max(1.0, person_box[3] - person_box[1])
    return distance(a, b) / height


def confidence_from_distance(value: float, near: float, far: float) -> float:
    if value <= near:
        return 1.0
    if value >= far:
        return 0.0
    return 1.0 - ((value - near) / (far - near))


def box_iou(a: BBox, b: BBox) -> float:
    ix1 = max(a[0], b[0])
    iy1 = max(a[1], b[1])
    ix2 = min(a[2], b[2])
    iy2 = min(a[3], b[3])
    inter = max(0.0, ix2 - ix1) * max(0.0, iy2 - iy1)
    if inter <= 0.0:
        return 0.0
    area_a = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    area_b = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    denom = area_a + area_b - inter
    return inter / denom if denom > 0.0 else 0.0


