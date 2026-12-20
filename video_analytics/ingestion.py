"""Ingestion: turn external payloads into validated detections.

Accepted shapes
---------------
* a dict ``{"camera_id": ..., "frame_index": ..., "timestamp": ...,
  "detections": [{"label": ..., "confidence": ..., "bbox": {...}}]}``
* a list of such frame dicts, or a flat list of detection dicts
* JSON Lines text (one frame or detection per line)
* CSV text with header
  ``camera_id,frame_index,timestamp,label,confidence,x_min,y_min,x_max,y_max``
"""
from __future__ import annotations

import csv
import io
import json
from typing import Any

from .models import BoundingBox, Detection, Frame, ObjectLabel
from .utils import new_id, parse_timestamp
from .validation import ValidationError, validate_detection


def parse_detection(raw: dict[str, Any], *, camera_id: str | None = None,
                    frame_index: int = 0, timestamp: Any = None) -> Detection:
    if not isinstance(raw, dict):
        raise ValidationError(f"detection payload must be an object, got {type(raw)}")
    bbox_raw = raw.get("bbox") or {}
    if isinstance(bbox_raw, (list, tuple)) and len(bbox_raw) == 4:
        bbox = BoundingBox(*(float(v) for v in bbox_raw))
    else:
        bbox = BoundingBox(
            float(bbox_raw.get("x_min", raw.get("x_min", 0.0))),
            float(bbox_raw.get("y_min", raw.get("y_min", 0.0))),
            float(bbox_raw.get("x_max", raw.get("x_max", 0.0))),
            float(bbox_raw.get("y_max", raw.get("y_max", 0.0))),
        )
    detection = Detection(
        detection_id=str(raw.get("detection_id") or new_id("det")),
        camera_id=str(raw.get("camera_id") or camera_id or ""),
        frame_index=int(raw.get("frame_index", frame_index)),
        timestamp=parse_timestamp(raw.get("timestamp", timestamp)),
        label=ObjectLabel.coerce(raw.get("label", "unknown")),
        confidence=float(raw.get("confidence", 0.0)),
        bbox=bbox,
        track_id=raw.get("track_id"),
        attributes=dict(raw.get("attributes", {})),
    )
    return validate_detection(detection)


def parse_frame(raw: dict[str, Any]) -> Frame:
    if not isinstance(raw, dict):
        raise ValidationError("frame payload must be an object")
    camera_id = str(raw.get("camera_id", ""))
    frame_index = int(raw.get("frame_index", 0))
    timestamp = parse_timestamp(raw.get("timestamp"))
    detections = [parse_detection(item, camera_id=camera_id,
                                  frame_index=frame_index, timestamp=timestamp)
                  for item in raw.get("detections", [])]
    return Frame(camera_id=camera_id, frame_index=frame_index,
                 timestamp=timestamp, width=int(raw.get("width", 1920)),
                 height=int(raw.get("height", 1080)), detections=detections)


def parse_payload(payload: Any) -> list[Frame]:
    """Normalise any supported payload into a list of frames."""
    if isinstance(payload, dict) and "detections" in payload:
        return [parse_frame(payload)]
    if isinstance(payload, dict):
        det = parse_detection(payload)
        return [Frame(det.camera_id, det.frame_index, det.timestamp,
                      detections=[det])]
    if isinstance(payload, list):
        frames: list[Frame] = []
        for item in payload:
            frames.extend(parse_payload(item))
        return frames
    raise ValidationError(f"unsupported payload type: {type(payload).__name__}")


def parse_json_lines(text: str) -> list[Frame]:
    frames: list[Frame] = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        try:
            frames.extend(parse_payload(json.loads(line)))
        except (json.JSONDecodeError, ValidationError) as exc:
            raise ValidationError(f"line {line_no}: {exc}") from exc
    return frames


def parse_csv(text: str) -> list[Frame]:
    reader = csv.DictReader(io.StringIO(text))
    required = {"camera_id", "label", "confidence",
                "x_min", "y_min", "x_max", "y_max"}
    if reader.fieldnames is None or not required.issubset(set(reader.fieldnames)):
        raise ValidationError(
            f"CSV header must include {sorted(required)}, got {reader.fieldnames}")
    grouped: dict[tuple[str, int, str], Frame] = {}
    for row in reader:
        det = parse_detection(row, camera_id=row["camera_id"],
                              frame_index=int(row.get("frame_index") or 0),
                              timestamp=row.get("timestamp"))
        key = (det.camera_id, det.frame_index, det.timestamp.isoformat())
        frame = grouped.setdefault(
            key, Frame(det.camera_id, det.frame_index, det.timestamp))
        frame.detections.append(det)
    return list(grouped.values())


def synthetic_frames(camera_id: str = "cam-01", frames: int = 30,
                     seed: int = 7) -> list[Frame]:
    """Deterministic demo traffic: people/vehicles drifting across the view.

    Used by the CLI ``demo`` command and by tests; no randomness leaks
    between runs because positions are pure functions of the index.
    """
    from datetime import datetime, timedelta, timezone
    start = datetime(2026, 1, 1, 9, 0, 0, tzinfo=timezone.utc)
    result: list[Frame] = []
    for index in range(frames):
        timestamp = start + timedelta(seconds=index)
        detections: list[Detection] = []
        # Two people walking left -> right at different speeds.
        for person, (speed, y) in enumerate(((0.02, 0.55), (0.012, 0.65))):
            x = 0.05 + speed * index + (seed % 3) * 0.01
            if x < 0.9:
                detections.append(Detection(
                    detection_id=f"syn-{camera_id}-{index}-p{person}", camera_id=camera_id,
                    frame_index=index, timestamp=timestamp,
                    label=ObjectLabel.PERSON, confidence=0.92 - person * 0.05,
                    bbox=BoundingBox(x, y, x + 0.06, y + 0.22)))
        # One vehicle crossing every third frame band.
        vx = 0.85 - 0.025 * index
        if vx > 0.05:
            detections.append(Detection(
                detection_id=f"syn-{camera_id}-{index}-v0", camera_id=camera_id,
                frame_index=index, timestamp=timestamp,
                label=ObjectLabel.VEHICLE, confidence=0.88,
                bbox=BoundingBox(vx, 0.30, vx + 0.14, 0.48)))
        result.append(Frame(camera_id, index, timestamp, detections=detections))
    return result
