"""Query layer: filtering, searching, sorting, and pagination."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Iterable, Sequence, TypeVar

from .models import Alert, Detection, Event, ObjectLabel
from .validation import validate_pagination

T = TypeVar("T")


def paginate(items: Sequence[T], page: int = 1,
             page_size: int = 50) -> dict[str, Any]:
    validate_pagination(page, page_size)
    total = len(items)
    start = (page - 1) * page_size
    chunk = list(items[start:start + page_size])
    return {"items": chunk, "page": page, "page_size": page_size,
            "total": total,
            "pages": (total + page_size - 1) // page_size if total else 0}


def filter_detections(detections: Iterable[Detection], *,
                      camera_id: str | None = None,
                      label: str | ObjectLabel | None = None,
                      min_confidence: float | None = None,
                      since: datetime | None = None,
                      until: datetime | None = None,
                      track_id: str | None = None) -> list[Detection]:
    wanted = ObjectLabel.coerce(label) if label else None
    result = []
    for det in detections:
        if camera_id and det.camera_id != camera_id:
            continue
        if wanted and det.label is not wanted:
            continue
        if min_confidence is not None and det.confidence < min_confidence:
            continue
        if since and det.timestamp < since:
            continue
        if until and det.timestamp > until:
            continue
        if track_id and det.track_id != track_id:
            continue
        result.append(det)
    return result


def filter_events(events: Iterable[Event], *, camera_id: str | None = None,
                  event_type: str | None = None, zone_id: str | None = None,
                  since: datetime | None = None,
                  until: datetime | None = None) -> list[Event]:
    result = []
    for event in events:
        if camera_id and event.camera_id != camera_id:
            continue
        if event_type and event.event_type.value != event_type:
            continue
        if zone_id and event.zone_id != zone_id:
            continue
        if since and event.timestamp < since:
            continue
        if until and event.timestamp > until:
            continue
        result.append(event)
    return result


def filter_alerts(alerts: Iterable[Alert], *, open_only: bool = False,
                  severity: str | None = None,
                  camera_id: str | None = None) -> list[Alert]:
    result = []
    for alert in alerts:
        if open_only and not alert.is_open:
            continue
        if severity and alert.severity.value != severity:
            continue
        if camera_id and alert.camera_id != camera_id:
            continue
        result.append(alert)
    return result


def search_events(events: Iterable[Event], text: str) -> list[Event]:
    needle = text.strip().lower()
    if not needle:
        return list(events)
    return [e for e in events
            if needle in e.message.lower()
            or needle in e.event_type.value
            or needle in e.camera_id.lower()]


def sort_detections(detections: Iterable[Detection],
                    by: str = "timestamp", descending: bool = False) -> list[Detection]:
    keys = {"timestamp": lambda d: d.timestamp,
            "confidence": lambda d: d.confidence,
            "label": lambda d: d.label.value,
            "camera_id": lambda d: d.camera_id}
    if by not in keys:
        raise ValueError(f"cannot sort detections by {by!r}")
    return sorted(detections, key=keys[by], reverse=descending)
