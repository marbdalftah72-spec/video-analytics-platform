"""Aggregation helpers: grouping, rolling windows, top-N, comparisons."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import timedelta
from typing import Callable, Iterable, Sequence, TypeVar

from .models import Detection
from .utils import bucket_start

T = TypeVar("T")


def group_by(items: Iterable[T], key: Callable[[T], str]) -> dict[str, list[T]]:
    groups: dict[str, list[T]] = defaultdict(list)
    for item in items:
        groups[key(item)].append(item)
    return dict(groups)


def count_by(items: Iterable[T], key: Callable[[T], str]) -> dict[str, int]:
    return dict(Counter(key(item) for item in items))


def top_n(counts: dict[str, int], n: int = 5) -> list[tuple[str, int]]:
    return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:n]


def rolling_counts(detections: Sequence[Detection],
                   window_seconds: float = 60.0) -> list[dict]:
    """For each detection, how many detections fall in the trailing window."""
    ordered = sorted(detections, key=lambda d: d.timestamp)
    result: list[dict] = []
    left = 0
    window = timedelta(seconds=window_seconds)
    for right, det in enumerate(ordered):
        while ordered[left].timestamp < det.timestamp - window:
            left += 1
        result.append({"timestamp": det.timestamp.isoformat(),
                       "count": right - left + 1})
    return result


def bucketed_label_counts(detections: Iterable[Detection],
                          bucket: str = "hour") -> list[dict]:
    per_bucket: dict[str, Counter] = defaultdict(Counter)
    for det in detections:
        key = bucket_start(det.timestamp, bucket).isoformat()
        per_bucket[key][det.label.value] += 1
    return [{"bucket": key, "labels": dict(per_bucket[key]),
             "total": sum(per_bucket[key].values())}
            for key in sorted(per_bucket)]


def compare_periods(current: dict[str, int],
                    previous: dict[str, int]) -> list[dict]:
    """Per-key change between two count dictionaries."""
    keys = sorted(set(current) | set(previous))
    rows: list[dict] = []
    for key in keys:
        cur, prev = current.get(key, 0), previous.get(key, 0)
        change = cur - prev
        pct = round(change / prev * 100.0, 1) if prev else None
        rows.append({"key": key, "current": cur, "previous": prev,
                     "change": change, "change_percent": pct})
    return rows


def share_of_total(counts: dict[str, int]) -> dict[str, float]:
    total = sum(counts.values())
    if total == 0:
        return {key: 0.0 for key in counts}
    return {key: round(value / total, 4) for key, value in counts.items()}


def busiest_camera(detections: Iterable[Detection]) -> str | None:
    counts = count_by(detections, lambda d: d.camera_id)
    if not counts:
        return None
    return top_n(counts, 1)[0][0]
