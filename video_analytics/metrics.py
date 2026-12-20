"""Metrics: counts, confidence, dwell time, throughput, heatmaps."""
from __future__ import annotations

from collections import Counter, defaultdict
from typing import Iterable, Sequence

from .detection import average_confidence, label_counts
from .models import Detection, Event, Track
from .utils import bucket_start, mean, median, percentile


def detections_per_camera(detections: Iterable[Detection]) -> dict[str, int]:
    return dict(Counter(d.camera_id for d in detections))


def detections_per_label(detections: Iterable[Detection]) -> dict[str, int]:
    return label_counts(detections)


def confidence_stats(detections: Iterable[Detection]) -> dict[str, float]:
    values = [d.confidence for d in detections]
    if not values:
        return {"count": 0, "mean": 0.0, "median": 0.0, "p95": 0.0,
                "min": 0.0, "max": 0.0}
    return {"count": len(values), "mean": round(mean(values), 4),
            "median": round(median(values), 4),
            "p95": round(percentile(values, 95), 4),
            "min": min(values), "max": max(values)}


def dwell_stats(tracks: Iterable[Track]) -> dict[str, float]:
    durations = [t.duration_seconds for t in tracks]
    if not durations:
        return {"tracks": 0, "mean_seconds": 0.0, "max_seconds": 0.0,
                "total_seconds": 0.0}
    return {"tracks": len(durations),
            "mean_seconds": round(mean(durations), 2),
            "max_seconds": round(max(durations), 2),
            "total_seconds": round(sum(durations), 2)}


def unique_tracks(detections: Iterable[Detection]) -> int:
    return len({d.track_id for d in detections if d.track_id})


def throughput_per_hour(detections: Sequence[Detection]) -> float:
    if len(detections) < 2:
        return float(len(detections))
    span = (max(d.timestamp for d in detections)
            - min(d.timestamp for d in detections)).total_seconds()
    if span <= 0:
        return float(len(detections))
    return round(len(detections) / span * 3600.0, 2)


def time_series(detections: Iterable[Detection],
                bucket: str = "hour") -> list[dict]:
    counts: Counter = Counter()
    for det in detections:
        counts[bucket_start(det.timestamp, bucket)] += 1
    return [{"bucket": key.isoformat(), "count": counts[key]}
            for key in sorted(counts)]


def heatmap(detections: Iterable[Detection], cols: int = 8,
            rows: int = 6) -> list[list[int]]:
    """Grid of detection centers — a poor-man's spatial heatmap."""
    grid = [[0] * cols for _ in range(rows)]
    for det in detections:
        x, y = det.bbox.center
        col = min(cols - 1, max(0, int(x * cols)))
        row = min(rows - 1, max(0, int(y * rows)))
        grid[row][col] += 1
    return grid


def peak_hour(detections: Iterable[Detection]) -> int | None:
    hours = Counter(d.timestamp.hour for d in detections)
    if not hours:
        return None
    return max(hours.items(), key=lambda item: item[1])[0]


def event_rate(events: Sequence[Event]) -> dict[str, int]:
    return dict(Counter(e.event_type.value for e in events))


def camera_summary(camera_id: str, detections: list[Detection],
                   tracks: list[Track]) -> dict:
    own = [d for d in detections if d.camera_id == camera_id]
    own_tracks = [t for t in tracks if t.camera_id == camera_id]
    return {"camera_id": camera_id, "detections": len(own),
            "by_label": label_counts(own),
            "average_confidence": round(average_confidence(own), 4),
            "unique_tracks": len(own_tracks),
            "dwell": dwell_stats(own_tracks),
            "peak_hour": peak_hour(own)}


def platform_summary(detections: list[Detection], tracks: list[Track],
                     events: list[Event]) -> dict:
    by_camera: dict[str, list[Detection]] = defaultdict(list)
    for det in detections:
        by_camera[det.camera_id].append(det)
    return {
        "total_detections": len(detections),
        "by_label": label_counts(detections),
        "by_camera": {k: len(v) for k, v in sorted(by_camera.items())},
        "confidence": confidence_stats(detections),
        "dwell": dwell_stats(tracks),
        "unique_tracks": len(tracks),
        "events": event_rate(events),
        "throughput_per_hour": throughput_per_hour(detections),
        "peak_hour": peak_hour(detections),
    }
