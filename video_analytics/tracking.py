"""Multi-object tracking by greedy IoU association.

Each frame, detections are matched to live tracks of the same label
and camera by highest IoU first. Unmatched detections start new
tracks; tracks unseen for ``max_missed`` frames are retired. This is
the classic SORT-style association step without a Kalman filter,
which is plenty for counting, dwell time, and zone analytics.
"""
from __future__ import annotations

from .models import Detection, Frame, Track
from .utils import new_id


class Tracker:
    def __init__(self, iou_threshold: float = 0.3, max_missed: int = 10) -> None:
        self.iou_threshold = iou_threshold
        self.max_missed = max_missed
        self.tracks: dict[str, Track] = {}
        self.retired: list[Track] = []

    def update(self, frame: Frame) -> list[Track]:
        """Associate one frame's detections; returns tracks touched."""
        candidates: list[tuple[float, str, int]] = []
        live = [t for t in self.tracks.values() if t.camera_id == frame.camera_id]
        for track in live:
            for index, det in enumerate(frame.detections):
                if det.label is not track.label:
                    continue
                score = track.last_bbox.iou(det.bbox)
                if score >= self.iou_threshold:
                    candidates.append((score, track.track_id, index))
        candidates.sort(reverse=True)
        matched_tracks: set[str] = set()
        matched_dets: set[int] = set()
        touched: list[Track] = []
        for _score, track_id, index in candidates:
            if track_id in matched_tracks or index in matched_dets:
                continue
            matched_tracks.add(track_id)
            matched_dets.add(index)
            track = self.tracks[track_id]
            det = frame.detections[index]
            det.track_id = track_id
            track.last_seen = frame.timestamp
            track.last_bbox = det.bbox
            track.hits += 1
            track.missed = 0
            track.history.append((frame.timestamp, det.bbox))
            touched.append(track)
        # Age unmatched tracks; retire stale ones.
        for track in list(live):
            if track.track_id not in matched_tracks:
                track.missed += 1
                if track.missed > self.max_missed:
                    self.retired.append(track)
                    del self.tracks[track.track_id]
        # Spawn tracks for unmatched detections.
        for index, det in enumerate(frame.detections):
            if index in matched_dets:
                continue
            track = Track(track_id=new_id("trk"), camera_id=frame.camera_id,
                          label=det.label, first_seen=frame.timestamp,
                          last_seen=frame.timestamp, last_bbox=det.bbox,
                          history=[(frame.timestamp, det.bbox)])
            det.track_id = track.track_id
            self.tracks[track.track_id] = track
            touched.append(track)
        return touched

    def active_tracks(self, camera_id: str | None = None) -> list[Track]:
        tracks = list(self.tracks.values())
        if camera_id:
            tracks = [t for t in tracks if t.camera_id == camera_id]
        return tracks

    def all_tracks(self) -> list[Track]:
        return list(self.tracks.values()) + list(self.retired)

    def get(self, track_id: str) -> Track | None:
        if track_id in self.tracks:
            return self.tracks[track_id]
        for track in self.retired:
            if track.track_id == track_id:
                return track
        return None

    def reset(self) -> None:
        self.tracks.clear()
        self.retired.clear()
