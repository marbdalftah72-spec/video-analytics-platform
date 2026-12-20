"""Input validation. Every public entry point validates before storing."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Iterable

from .models import BoundingBox, Camera, Detection, Rule, Zone

_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-]{0,63}$")


class ValidationError(ValueError):
    """Raised when user-supplied data fails validation."""


def validate_id(value: Any, field_name: str = "id") -> str:
    if not isinstance(value, str) or not _ID_RE.match(value.strip()):
        raise ValidationError(
            f"{field_name} must be 1-64 chars of letters/digits/_/- : {value!r}")
    return value.strip()


def validate_name(value: Any, field_name: str = "name") -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(f"{field_name} must be a non-empty string")
    if len(value) > 200:
        raise ValidationError(f"{field_name} is too long (max 200 chars)")
    return value.strip()


def validate_confidence(value: Any) -> float:
    try:
        conf = float(value)
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"confidence is not a number: {value!r}") from exc
    if not 0.0 <= conf <= 1.0:
        raise ValidationError(f"confidence must be in [0, 1], got {conf}")
    return conf


def validate_bbox(bbox: BoundingBox) -> BoundingBox:
    for name, coord in (("x_min", bbox.x_min), ("y_min", bbox.y_min),
                        ("x_max", bbox.x_max), ("y_max", bbox.y_max)):
        if not 0.0 <= coord <= 1.0:
            raise ValidationError(f"bbox {name} must be in [0, 1], got {coord}")
    if bbox.x_max <= bbox.x_min or bbox.y_max <= bbox.y_min:
        raise ValidationError("bbox must have positive width and height")
    return bbox


def validate_polygon(polygon: Iterable[tuple[float, float]]) -> list[tuple[float, float]]:
    points = [(float(x), float(y)) for x, y in polygon]
    if len(points) < 3:
        raise ValidationError("zone polygon needs at least 3 points")
    for x, y in points:
        if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
            raise ValidationError(f"polygon point out of [0,1] range: {(x, y)}")
    return points


def validate_timestamp(value: Any) -> datetime:
    if not isinstance(value, datetime):
        raise ValidationError(f"timestamp must be a datetime, got {type(value).__name__}")
    return value


def validate_fps(value: Any) -> float:
    fps = float(value)
    if not 0.1 <= fps <= 240.0:
        raise ValidationError(f"fps must be in [0.1, 240], got {fps}")
    return fps


def validate_camera(camera: Camera) -> Camera:
    validate_id(camera.camera_id, "camera_id")
    validate_name(camera.name, "camera name")
    validate_fps(camera.fps)
    width, height = camera.resolution
    if width <= 0 or height <= 0:
        raise ValidationError("camera resolution must be positive")
    return camera


def validate_zone(zone: Zone) -> Zone:
    validate_id(zone.zone_id, "zone_id")
    validate_id(zone.camera_id, "camera_id")
    validate_name(zone.name, "zone name")
    validate_polygon(zone.polygon)
    if zone.capacity is not None and zone.capacity < 0:
        raise ValidationError("zone capacity cannot be negative")
    return zone


def validate_detection(detection: Detection) -> Detection:
    validate_id(detection.detection_id, "detection_id")
    validate_id(detection.camera_id, "camera_id")
    validate_confidence(detection.confidence)
    validate_bbox(detection.bbox)
    validate_timestamp(detection.timestamp)
    if detection.frame_index < 0:
        raise ValidationError("frame_index cannot be negative")
    return detection


def validate_rule(rule: Rule) -> Rule:
    validate_id(rule.rule_id, "rule_id")
    validate_name(rule.name, "rule name")
    if rule.threshold is not None and rule.threshold < 1:
        raise ValidationError("rule threshold must be >= 1")
    if rule.cooldown_seconds < 0:
        raise ValidationError("cooldown_seconds cannot be negative")
    return rule


def validate_pagination(page: int, page_size: int) -> tuple[int, int]:
    if page < 1:
        raise ValidationError("page must be >= 1")
    if not 1 <= page_size <= 1000:
        raise ValidationError("page_size must be in [1, 1000]")
    return page, page_size
