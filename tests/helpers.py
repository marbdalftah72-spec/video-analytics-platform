"""Shared builders for the test suite."""
from datetime import datetime, timedelta, timezone

from video_analytics.models import BoundingBox, Detection, Frame, ObjectLabel

BASE = datetime(2026, 1, 1, 9, 0, 0, tzinfo=timezone.utc)


def make_detection(det_id="det-1", camera_id="cam-01", frame_index=0,
                   seconds=0, label=ObjectLabel.PERSON, confidence=0.9,
                   bbox=(0.1, 0.5, 0.2, 0.8), track_id=None):
    return Detection(
        detection_id=det_id, camera_id=camera_id, frame_index=frame_index,
        timestamp=BASE + timedelta(seconds=seconds), label=label,
        confidence=confidence, bbox=BoundingBox(*bbox), track_id=track_id)


def make_frame(frame_index=0, seconds=None, detections=None,
               camera_id="cam-01"):
    return Frame(camera_id=camera_id, frame_index=frame_index,
                 timestamp=BASE + timedelta(
                     seconds=frame_index if seconds is None else seconds),
                 detections=detections or [])
