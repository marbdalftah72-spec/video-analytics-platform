"""Export detections/events/alerts to JSON, JSON Lines, and CSV."""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Iterable

from .models import Alert, Detection, Event


def detections_to_json(detections: Iterable[Detection], indent: int = 2) -> str:
    return json.dumps([d.to_dict() for d in detections], indent=indent)


def detections_to_jsonl(detections: Iterable[Detection]) -> str:
    return "\n".join(json.dumps(d.to_dict()) for d in detections)


def detections_to_csv(detections: Iterable[Detection]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["detection_id", "camera_id", "frame_index", "timestamp",
                     "label", "confidence", "track_id",
                     "x_min", "y_min", "x_max", "y_max"])
    for det in detections:
        writer.writerow([det.detection_id, det.camera_id, det.frame_index,
                         det.timestamp.isoformat(), det.label.value,
                         f"{det.confidence:.4f}", det.track_id or "",
                         det.bbox.x_min, det.bbox.y_min,
                         det.bbox.x_max, det.bbox.y_max])
    return buffer.getvalue()


def events_to_csv(events: Iterable[Event]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["event_id", "event_type", "camera_id", "timestamp",
                     "zone_id", "track_id", "label", "message"])
    for event in events:
        writer.writerow([event.event_id, event.event_type.value,
                         event.camera_id, event.timestamp.isoformat(),
                         event.zone_id or "", event.track_id or "",
                         event.label.value if event.label else "",
                         event.message])
    return buffer.getvalue()


def events_to_json(events: Iterable[Event], indent: int = 2) -> str:
    return json.dumps([e.to_dict() for e in events], indent=indent)


def alerts_to_csv(alerts: Iterable[Alert]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["alert_id", "rule_id", "severity", "camera_id",
                     "created_at", "acknowledged", "resolved", "message"])
    for alert in alerts:
        writer.writerow([alert.alert_id, alert.rule_id, alert.severity.value,
                         alert.camera_id, alert.created_at.isoformat(),
                         alert.acknowledged, alert.resolved, alert.message])
    return buffer.getvalue()


def write_export(content: str, path: str | Path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return target
