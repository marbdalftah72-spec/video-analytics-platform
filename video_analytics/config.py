"""Platform configuration with validation and JSON round-tripping."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any

from .validation import ValidationError, validate_confidence


@dataclass
class PlatformConfig:
    """Tunable thresholds for the whole pipeline."""

    min_confidence: float = 0.45
    nms_iou_threshold: float = 0.50
    tracker_iou_threshold: float = 0.30
    tracker_max_missed: int = 10
    loitering_seconds: float = 120.0
    alert_cooldown_seconds: float = 60.0
    retention_days: int = 30
    default_page_size: int = 50
    enabled_labels: list[str] = field(default_factory=lambda: [
        "person", "vehicle", "bicycle", "animal", "bag", "package", "unknown"])

    def validate(self) -> "PlatformConfig":
        validate_confidence(self.min_confidence)
        validate_confidence(self.nms_iou_threshold)
        validate_confidence(self.tracker_iou_threshold)
        if self.tracker_max_missed < 0:
            raise ValidationError("tracker_max_missed cannot be negative")
        if self.loitering_seconds <= 0:
            raise ValidationError("loitering_seconds must be positive")
        if self.retention_days < 1:
            raise ValidationError("retention_days must be >= 1")
        if not 1 <= self.default_page_size <= 1000:
            raise ValidationError("default_page_size must be in [1, 1000]")
        return self

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "PlatformConfig":
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        filtered = {k: v for k, v in data.items() if k in known}
        return cls(**filtered).validate()

    @classmethod
    def from_env(cls, prefix: str = "VA_") -> "PlatformConfig":
        """Read overrides such as ``VA_MIN_CONFIDENCE=0.6`` from the environment."""
        data: dict[str, Any] = {}
        mapping = {
            "MIN_CONFIDENCE": ("min_confidence", float),
            "NMS_IOU_THRESHOLD": ("nms_iou_threshold", float),
            "TRACKER_IOU_THRESHOLD": ("tracker_iou_threshold", float),
            "TRACKER_MAX_MISSED": ("tracker_max_missed", int),
            "LOITERING_SECONDS": ("loitering_seconds", float),
            "RETENTION_DAYS": ("retention_days", int),
        }
        for env_name, (field_name, caster) in mapping.items():
            raw = os.environ.get(prefix + env_name)
            if raw is not None:
                data[field_name] = caster(raw)
        return cls.from_dict(data)

    def save(self, path: str | Path) -> Path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(self.to_dict(), indent=2), encoding="utf-8")
        return target

    @classmethod
    def load(cls, path: str | Path) -> "PlatformConfig":
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
