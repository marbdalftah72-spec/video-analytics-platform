"""Core domain models for the Video Analytics Platform.

All models are plain dataclasses with ``to_dict`` / ``from_dict``
serialisation so they can be persisted as JSON, exported to CSV,
or returned from the API-like facade without third-party libraries.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum
from typing import Any


def _now() -> datetime:
    return datetime.now(timezone.utc)


class ObjectLabel(str, Enum):
    PERSON = "person"
    VEHICLE = "vehicle"
    BICYCLE = "bicycle"
    ANIMAL = "animal"
    BAG = "bag"
    PACKAGE = "package"
    UNKNOWN = "unknown"

    @classmethod
    def coerce(cls, value: Any) -> "ObjectLabel":
        if isinstance(value, cls):
            return value
        try:
            return cls(str(value).strip().lower())
        except ValueError:
            return cls.UNKNOWN


class EventType(str, Enum):
    OBJECT_DETECTED = "object_detected"
    ZONE_ENTER = "zone_enter"
    ZONE_EXIT = "zone_exit"
    COUNT_THRESHOLD = "count_threshold"
    LOITERING = "loitering"
    CAMERA_OFFLINE = "camera_offline"
    CAMERA_ONLINE = "camera_online"
    MOTION = "motion"


class AlertSeverity(str, Enum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"

    @property
    def rank(self) -> int:
        return {"info": 1, "warning": 2, "critical": 3}[self.value]


class CameraStatus(str, Enum):
    ONLINE = "online"
    OFFLINE = "offline"
    MAINTENANCE = "maintenance"


@dataclass(frozen=True)
class BoundingBox:
    """Axis-aligned box in normalised [0, 1] image coordinates."""

    x_min: float
    y_min: float
    x_max: float
    y_max: float

    @property
    def width(self) -> float:
        return max(0.0, self.x_max - self.x_min)

    @property
    def height(self) -> float:
        return max(0.0, self.y_max - self.y_min)

    @property
    def area(self) -> float:
        return self.width * self.height

    @property
    def center(self) -> tuple[float, float]:
        return ((self.x_min + self.x_max) / 2.0, (self.y_min + self.y_max) / 2.0)

    @property
    def bottom_center(self) -> tuple[float, float]:
        return ((self.x_min + self.x_max) / 2.0, self.y_max)

    def iou(self, other: "BoundingBox") -> float:
        """Intersection-over-union with another box (0.0 .. 1.0)."""
        ix_min = max(self.x_min, other.x_min)
        iy_min = max(self.y_min, other.y_min)
        ix_max = min(self.x_max, other.x_max)
        iy_max = min(self.y_max, other.y_max)
        inter = max(0.0, ix_max - ix_min) * max(0.0, iy_max - iy_min)
        union = self.area + other.area - inter
        return inter / union if union > 0 else 0.0

    def contains_point(self, x: float, y: float) -> bool:
        return self.x_min <= x <= self.x_max and self.y_min <= y <= self.y_max

    def expanded(self, margin: float) -> "BoundingBox":
        return BoundingBox(
            max(0.0, self.x_min - margin), max(0.0, self.y_min - margin),
            min(1.0, self.x_max + margin), min(1.0, self.y_max + margin),
        )

    def to_dict(self) -> dict[str, float]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BoundingBox":
        return cls(float(data["x_min"]), float(data["y_min"]),
                   float(data["x_max"]), float(data["y_max"]))


@dataclass
class Camera:
    camera_id: str
    name: str
    location: str = ""
    stream_url: str = ""
    fps: float = 15.0
    resolution: tuple[int, int] = (1920, 1080)
    status: CameraStatus = CameraStatus.ONLINE
    tags: list[str] = field(default_factory=list)
    created_at: datetime = field(default_factory=_now)

    @property
    def is_online(self) -> bool:
        return self.status is CameraStatus.ONLINE

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["status"] = self.status.value
        d["resolution"] = list(self.resolution)
        d["created_at"] = self.created_at.isoformat()
        return d

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Camera":
        return cls(
            camera_id=data["camera_id"], name=data["name"],
            location=data.get("location", ""), stream_url=data.get("stream_url", ""),
            fps=float(data.get("fps", 15.0)),
            resolution=tuple(data.get("resolution", (1920, 1080))),  # type: ignore[arg-type]
            status=CameraStatus(data.get("status", "online")),
            tags=list(data.get("tags", [])),
            created_at=_parse_dt(data.get("created_at")),
        )


@dataclass
class Zone:
    """A polygonal region of interest inside a camera view."""

    zone_id: str
    camera_id: str
    name: str
    polygon: list[tuple[float, float]]
    capacity: int | None = None
    labels: list[ObjectLabel] = field(default_factory=list)

    def contains(self, x: float, y: float) -> bool:
        """Ray-casting point-in-polygon test."""
        inside = False
        pts = self.polygon
        j = len(pts) - 1
        for i in range(len(pts)):
            xi, yi = pts[i]
            xj, yj = pts[j]
            if (yi > y) != (yj > y):
                x_cross = (xj - xi) * (y - yi) / (yj - yi) + xi
                if x < x_cross:
                    inside = not inside
            j = i
        return inside

    def to_dict(self) -> dict[str, Any]:
        return {"zone_id": self.zone_id, "camera_id": self.camera_id,
                "name": self.name, "polygon": [list(p) for p in self.polygon],
                "capacity": self.capacity,
                "labels": [label.value for label in self.labels]}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Zone":
        return cls(zone_id=data["zone_id"], camera_id=data["camera_id"],
                   name=data["name"],
                   polygon=[tuple(p) for p in data["polygon"]],  # type: ignore[misc]
                   capacity=data.get("capacity"),
                   labels=[ObjectLabel.coerce(v) for v in data.get("labels", [])])


@dataclass
class Detection:
    detection_id: str
    camera_id: str
    frame_index: int
    timestamp: datetime
    label: ObjectLabel
    confidence: float
    bbox: BoundingBox
    track_id: str | None = None
    attributes: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"detection_id": self.detection_id, "camera_id": self.camera_id,
                "frame_index": self.frame_index,
                "timestamp": self.timestamp.isoformat(),
                "label": self.label.value, "confidence": self.confidence,
                "bbox": self.bbox.to_dict(), "track_id": self.track_id,
                "attributes": dict(self.attributes)}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Detection":
        return cls(detection_id=data["detection_id"], camera_id=data["camera_id"],
                   frame_index=int(data.get("frame_index", 0)),
                   timestamp=_parse_dt(data.get("timestamp")),
                   label=ObjectLabel.coerce(data.get("label", "unknown")),
                   confidence=float(data.get("confidence", 0.0)),
                   bbox=BoundingBox.from_dict(data["bbox"]),
                   track_id=data.get("track_id"),
                   attributes=dict(data.get("attributes", {})))


@dataclass
class Frame:
    camera_id: str
    frame_index: int
    timestamp: datetime
    width: int = 1920
    height: int = 1080
    detections: list[Detection] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {"camera_id": self.camera_id, "frame_index": self.frame_index,
                "timestamp": self.timestamp.isoformat(), "width": self.width,
                "height": self.height,
                "detections": [d.to_dict() for d in self.detections]}


@dataclass
class Track:
    track_id: str
    camera_id: str
    label: ObjectLabel
    first_seen: datetime
    last_seen: datetime
    last_bbox: BoundingBox
    hits: int = 1
    missed: int = 0
    history: list[tuple[datetime, BoundingBox]] = field(default_factory=list)
    zones_visited: list[str] = field(default_factory=list)

    @property
    def duration_seconds(self) -> float:
        return max(0.0, (self.last_seen - self.first_seen).total_seconds())

    def to_dict(self) -> dict[str, Any]:
        return {"track_id": self.track_id, "camera_id": self.camera_id,
                "label": self.label.value,
                "first_seen": self.first_seen.isoformat(),
                "last_seen": self.last_seen.isoformat(),
                "last_bbox": self.last_bbox.to_dict(), "hits": self.hits,
                "missed": self.missed, "duration_seconds": self.duration_seconds,
                "zones_visited": list(self.zones_visited)}


@dataclass
class Event:
    event_id: str
    event_type: EventType
    camera_id: str
    timestamp: datetime
    message: str
    zone_id: str | None = None
    track_id: str | None = None
    label: ObjectLabel | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {"event_id": self.event_id, "event_type": self.event_type.value,
                "camera_id": self.camera_id, "timestamp": self.timestamp.isoformat(),
                "message": self.message, "zone_id": self.zone_id,
                "track_id": self.track_id,
                "label": self.label.value if self.label else None,
                "metadata": dict(self.metadata)}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Event":
        return cls(event_id=data["event_id"],
                   event_type=EventType(data["event_type"]),
                   camera_id=data["camera_id"],
                   timestamp=_parse_dt(data.get("timestamp")),
                   message=data.get("message", ""), zone_id=data.get("zone_id"),
                   track_id=data.get("track_id"),
                   label=ObjectLabel.coerce(data["label"]) if data.get("label") else None,
                   metadata=dict(data.get("metadata", {})))


@dataclass
class Rule:
    rule_id: str
    name: str
    event_type: EventType
    severity: AlertSeverity = AlertSeverity.WARNING
    camera_id: str | None = None
    zone_id: str | None = None
    label: ObjectLabel | None = None
    threshold: int | None = None
    cooldown_seconds: float = 60.0
    enabled: bool = True

    def matches(self, event: Event) -> bool:
        if not self.enabled or event.event_type is not self.event_type:
            return False
        if self.camera_id and event.camera_id != self.camera_id:
            return False
        if self.zone_id and event.zone_id != self.zone_id:
            return False
        if self.label and event.label is not self.label:
            return False
        return True

    def to_dict(self) -> dict[str, Any]:
        return {"rule_id": self.rule_id, "name": self.name,
                "event_type": self.event_type.value, "severity": self.severity.value,
                "camera_id": self.camera_id, "zone_id": self.zone_id,
                "label": self.label.value if self.label else None,
                "threshold": self.threshold,
                "cooldown_seconds": self.cooldown_seconds, "enabled": self.enabled}


@dataclass
class Alert:
    alert_id: str
    rule_id: str
    event_id: str
    severity: AlertSeverity
    camera_id: str
    message: str
    created_at: datetime = field(default_factory=_now)
    acknowledged: bool = False
    resolved: bool = False
    acknowledged_by: str | None = None

    @property
    def is_open(self) -> bool:
        return not self.resolved

    def to_dict(self) -> dict[str, Any]:
        return {"alert_id": self.alert_id, "rule_id": self.rule_id,
                "event_id": self.event_id, "severity": self.severity.value,
                "camera_id": self.camera_id, "message": self.message,
                "created_at": self.created_at.isoformat(),
                "acknowledged": self.acknowledged, "resolved": self.resolved,
                "acknowledged_by": self.acknowledged_by}


def _parse_dt(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value
    if not value:
        return _now()
    text = str(value).replace("Z", "+00:00")
    parsed = datetime.fromisoformat(text)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)
