"""Video Analytics Platform.

A dependency-free Python platform for camera registries, object
detection post-processing, multi-object tracking, zone analytics,
event generation, alerting, metrics, reporting, and export.

Quick start::

    from video_analytics import VideoAnalyticsAPI
    from video_analytics.ingestion import synthetic_frames

    api = VideoAnalyticsAPI()
    api.create_camera("cam-01", "Entrance")
    api.pipeline.process_frames(synthetic_frames("cam-01", frames=30))
    print(api.generate_report())
"""
from .api import VideoAnalyticsAPI
from .config import PlatformConfig
from .models import (Alert, AlertSeverity, BoundingBox, Camera, CameraStatus,
                     Detection, Event, EventType, Frame, ObjectLabel, Rule,
                     Track, Zone)
from .pipeline import Pipeline
from .storage import Store

__version__ = "1.0.0"

__all__ = [
    "VideoAnalyticsAPI", "PlatformConfig", "Pipeline", "Store",
    "Alert", "AlertSeverity", "BoundingBox", "Camera", "CameraStatus",
    "Detection", "Event", "EventType", "Frame", "ObjectLabel", "Rule",
    "Track", "Zone", "__version__",
]
