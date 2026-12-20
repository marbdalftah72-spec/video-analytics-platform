import tempfile
import unittest
from pathlib import Path

from helpers import make_detection
from video_analytics import detection as det_mod
from video_analytics.ingestion import (parse_csv, parse_frame,
                                       parse_json_lines, parse_payload,
                                       synthetic_frames)
from video_analytics.models import Camera, ObjectLabel, Zone
from video_analytics.storage import Store
from video_analytics.validation import ValidationError


class TestIngestion(unittest.TestCase):
    def test_parse_frame_dict(self):
        frame = parse_frame({
            "camera_id": "cam-01", "frame_index": 3,
            "timestamp": "2026-01-01T09:00:03Z",
            "detections": [{"label": "person", "confidence": 0.9,
                            "bbox": {"x_min": 0.1, "y_min": 0.5,
                                     "x_max": 0.2, "y_max": 0.8}}]})
        self.assertEqual(frame.frame_index, 3)
        self.assertEqual(len(frame.detections), 1)
        self.assertEqual(frame.detections[0].camera_id, "cam-01")

    def test_parse_payload_list_and_single_detection(self):
        frames = parse_payload([
            {"camera_id": "cam-01", "frame_index": 0, "detections": []},
            {"camera_id": "cam-01", "frame_index": 1, "label": "vehicle",
             "confidence": 0.8, "bbox": [0.3, 0.3, 0.5, 0.5]}])
        self.assertEqual(len(frames), 2)
        self.assertEqual(frames[1].detections[0].label, ObjectLabel.VEHICLE)

    def test_parse_json_lines_and_bad_line(self):
        text = ('{"camera_id":"cam-01","frame_index":0,"detections":[]}\n'
                '\n'
                '{"camera_id":"cam-01","frame_index":1,"detections":[]}\n')
        self.assertEqual(len(parse_json_lines(text)), 2)
        with self.assertRaises(ValidationError):
            parse_json_lines("{not json}")

    def test_parse_csv_groups_frames(self):
        text = ("camera_id,frame_index,timestamp,label,confidence,"
                "x_min,y_min,x_max,y_max\n"
                "cam-01,0,2026-01-01T09:00:00Z,person,0.9,0.1,0.5,0.2,0.8\n"
                "cam-01,0,2026-01-01T09:00:00Z,vehicle,0.8,0.3,0.3,0.5,0.5\n")
        frames = parse_csv(text)
        self.assertEqual(len(frames), 1)
        self.assertEqual(len(frames[0].detections), 2)

    def test_parse_csv_bad_header(self):
        with self.assertRaises(ValidationError):
            parse_csv("a,b,c\n1,2,3\n")

    def test_synthetic_frames_deterministic(self):
        first = synthetic_frames(frames=10)
        second = synthetic_frames(frames=10)
        self.assertEqual([len(f.detections) for f in first],
                         [len(f.detections) for f in second])
        self.assertTrue(all(f.detections for f in first))

    def test_invalid_detection_payload_rejected(self):
        with self.assertRaises(ValidationError):
            parse_payload({"camera_id": "cam-01", "label": "person",
                           "confidence": 2.0, "bbox": [0.1, 0.1, 0.2, 0.2]})


class TestDetectionProcessing(unittest.TestCase):
    def setUp(self):
        self.dets = [
            make_detection("d1", confidence=0.95, bbox=(0.10, 0.5, 0.20, 0.8)),
            make_detection("d2", confidence=0.90, bbox=(0.11, 0.5, 0.21, 0.8)),
            make_detection("d3", confidence=0.40, label=ObjectLabel.VEHICLE,
                           bbox=(0.60, 0.3, 0.80, 0.5)),
        ]

    def test_filter_by_confidence_and_label(self):
        self.assertEqual(len(det_mod.filter_by_confidence(self.dets, 0.5)), 2)
        self.assertEqual(
            len(det_mod.filter_by_label(self.dets, ["vehicle"])), 1)

    def test_nms_suppresses_overlap_same_label(self):
        kept = det_mod.non_max_suppression(self.dets, 0.5)
        self.assertEqual([d.detection_id for d in kept], ["d1", "d3"])

    def test_deduplicate(self):
        doubled = self.dets + [self.dets[0]]
        self.assertEqual(len(det_mod.deduplicate(doubled)), 3)

    def test_counts_histogram_top(self):
        self.assertEqual(det_mod.label_counts(self.dets),
                         {"person": 2, "vehicle": 1})
        histogram = det_mod.confidence_histogram(self.dets, buckets=10)
        self.assertEqual(sum(histogram), 3)
        self.assertEqual(det_mod.top_detections(self.dets, 1)[0].detection_id,
                         "d1")
        self.assertAlmostEqual(det_mod.average_confidence(self.dets), 0.75)


class TestStorage(unittest.TestCase):
    def setUp(self):
        self.store = Store()
        self.store.add_camera(Camera("cam-01", "Entrance"))

    def test_duplicate_camera_rejected(self):
        with self.assertRaises(ValueError):
            self.store.add_camera(Camera("cam-01", "Again"))

    def test_zone_requires_known_camera(self):
        zone = Zone("z1", "cam-99", "Nowhere",
                    [(0, 0), (1, 0), (1, 1)])
        with self.assertRaises(KeyError):
            self.store.add_zone(zone)

    def test_remove_camera_cascades_zones(self):
        self.store.add_zone(Zone("z1", "cam-01", "Lobby",
                                 [(0, 0), (1, 0), (1, 1)]))
        self.store.remove_camera("cam-01")
        self.assertEqual(self.store.counts()["zones"], 0)

    def test_save_load_round_trip(self):
        self.store.add_detection(make_detection())
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "snapshot.json"
            self.store.save(path)
            loaded = Store.load(path)
        self.assertEqual(loaded.counts(), self.store.counts())
        self.assertIn("cam-01", loaded.cameras)

    def test_prune_old_detections(self):
        self.store.add_detection(make_detection("old", seconds=0))
        from datetime import timedelta
        from helpers import BASE
        removed = self.store.prune(30, now=BASE + timedelta(days=60))
        self.assertEqual(removed["detections"], 1)
        self.assertEqual(self.store.counts()["detections"], 0)


if __name__ == "__main__":
    unittest.main()
