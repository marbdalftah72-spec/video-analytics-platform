"""Detection post-processing: filtering, NMS, de-duplication, scoring."""
from __future__ import annotations

from collections import Counter
from typing import Iterable, Sequence

from .models import Detection, ObjectLabel
from .utils import mean


def filter_by_confidence(detections: Iterable[Detection],
                         min_confidence: float) -> list[Detection]:
    return [d for d in detections if d.confidence >= min_confidence]


def filter_by_label(detections: Iterable[Detection],
                    labels: Iterable[ObjectLabel | str]) -> list[Detection]:
    wanted = {ObjectLabel.coerce(label) for label in labels}
    return [d for d in detections if d.label in wanted]


def filter_by_size(detections: Iterable[Detection], *, min_area: float = 0.0,
                   max_area: float = 1.0) -> list[Detection]:
    return [d for d in detections if min_area <= d.bbox.area <= max_area]


def non_max_suppression(detections: Sequence[Detection],
                        iou_threshold: float = 0.5) -> list[Detection]:
    """Greedy per-label NMS: keep the most confident box, drop overlaps."""
    ordered = sorted(detections, key=lambda d: d.confidence, reverse=True)
    kept: list[Detection] = []
    for candidate in ordered:
        suppressed = any(
            candidate.label is chosen.label
            and candidate.bbox.iou(chosen.bbox) > iou_threshold
            for chosen in kept)
        if not suppressed:
            kept.append(candidate)
    return kept


def deduplicate(detections: Iterable[Detection]) -> list[Detection]:
    """Drop exact repeats (same id, or same camera/frame/label/box)."""
    seen_ids: set[str] = set()
    seen_keys: set[tuple] = set()
    result: list[Detection] = []
    for det in detections:
        key = (det.camera_id, det.frame_index, det.label.value,
               round(det.bbox.x_min, 4), round(det.bbox.y_min, 4),
               round(det.bbox.x_max, 4), round(det.bbox.y_max, 4))
        if det.detection_id in seen_ids or key in seen_keys:
            continue
        seen_ids.add(det.detection_id)
        seen_keys.add(key)
        result.append(det)
    return result


def label_counts(detections: Iterable[Detection]) -> dict[str, int]:
    return dict(Counter(d.label.value for d in detections))


def average_confidence(detections: Iterable[Detection]) -> float:
    return mean([d.confidence for d in detections])


def confidence_histogram(detections: Iterable[Detection],
                         buckets: int = 10) -> list[int]:
    if buckets < 1:
        raise ValueError("buckets must be >= 1")
    histogram = [0] * buckets
    for det in detections:
        index = min(buckets - 1, int(det.confidence * buckets))
        histogram[index] += 1
    return histogram


def top_detections(detections: Iterable[Detection], limit: int = 10) -> list[Detection]:
    return sorted(detections, key=lambda d: d.confidence, reverse=True)[:limit]


def merge_detections(*groups: Iterable[Detection]) -> list[Detection]:
    merged: list[Detection] = []
    for group in groups:
        merged.extend(group)
    return deduplicate(merged)
