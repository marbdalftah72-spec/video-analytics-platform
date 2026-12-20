import os
import unittest
from unittest import mock

from helpers import BASE, make_detection
from video_analytics.config import PlatformConfig
from video_analytics.models import (BoundingBox, Camera, ObjectLabel, Zone)
from video_analytics.utils import (bucket_start, chunked, human_duration,
                                   median, percentile, slugify)
from video_analytics.validation import (ValidationError, validate_bbox,
                                        validate_confidence, validate_id,
                                        validate_polygon)


class TestBoundingBox(unittest.TestCase):
    def test_area_and_center(self):
        box = BoundingBox(0.1, 0.2, 0.5, 0.6)
        self.assertAlmostEqual(box.area, 0.16)
        self.assertEqual(box.center, (0.3, 0.4))
        self.assertEqual(box.bottom_center, (0.3, 0.6))

    def test_iou_identical_and_disjoint(self):
        box = BoundingBox(0.1, 0.1, 0.4, 0.4)
        self.assertAlmostEqual(box.iou(box), 1.0)
        self.assertEqual(box.iou(BoundingBox(0.6, 0.6, 0.9, 0.9)), 0.0)

    def test_iou_partial(self):
        a = BoundingBox(0.0, 0.0, 0.5, 0.5)
        b = BoundingBox(0.25, 0.0, 0.75, 0.5)
        self.assertAlmostEqual(a.iou(b), 0.125 / 0.375, places=6)

    def test_contains_and_expanded_clamps(self):
        box = BoundingBox(0.05, 0.05, 0.2, 0.2)
        self.assertTrue(box.contains_point(0.1, 0.1))
        self.assertFalse(box.contains_point(0.5, 0.1))
        expanded = box.expanded(0.1)
        self.assertEqual(expanded.x_min, 0.0)


class TestModels(unittest.TestCase):
    def test_label_coerce_unknown(self):
        self.assertIs(ObjectLabel.coerce("PERSON"), ObjectLabel.PERSON)
        self.assertIs(ObjectLabel.coerce("spaceship"), ObjectLabel.UNKNOWN)

    def test_camera_round_trip(self):
        camera = Camera("cam-01", "Entrance", location="Lobby", tags=["a"])
        clone = Camera.from_dict(camera.to_dict())
        self.assertEqual(clone.camera_id, "cam-01")
        self.assertEqual(clone.tags, ["a"])
        self.assertTrue(clone.is_online)

    def test_zone_contains_and_round_trip(self):
        zone = Zone("z1", "cam-01", "Lobby",
                    [(0.2, 0.2), (0.8, 0.2), (0.8, 0.8), (0.2, 0.8)],
                    capacity=5, labels=[ObjectLabel.PERSON])
        self.assertTrue(zone.contains(0.5, 0.5))
        self.assertFalse(zone.contains(0.05, 0.5))
        clone = Zone.from_dict(zone.to_dict())
        self.assertEqual(clone.capacity, 5)
        self.assertEqual(clone.labels, [ObjectLabel.PERSON])

    def test_detection_round_trip(self):
        det = make_detection()
        clone = type(det).from_dict(det.to_dict())
        self.assertEqual(clone.detection_id, det.detection_id)
        self.assertEqual(clone.bbox, det.bbox)


class TestValidation(unittest.TestCase):
    def test_bad_id_rejected(self):
        with self.assertRaises(ValidationError):
            validate_id("bad id with spaces")
        with self.assertRaises(ValidationError):
            validate_id("")

    def test_confidence_range(self):
        self.assertEqual(validate_confidence(0.5), 0.5)
        with self.assertRaises(ValidationError):
            validate_confidence(1.5)

    def test_bbox_validation(self):
        with self.assertRaises(ValidationError):
            validate_bbox(BoundingBox(0.5, 0.5, 0.4, 0.9))
        with self.assertRaises(ValidationError):
            validate_bbox(BoundingBox(-0.1, 0.0, 0.5, 0.5))

    def test_polygon_needs_three_points(self):
        with self.assertRaises(ValidationError):
            validate_polygon([(0.1, 0.1), (0.2, 0.2)])


class TestConfigAndUtils(unittest.TestCase):
    def test_config_round_trip_and_validation(self):
        config = PlatformConfig.from_dict({"min_confidence": 0.6,
                                           "unknown_key": 1})
        self.assertEqual(config.min_confidence, 0.6)
        with self.assertRaises(ValidationError):
            PlatformConfig(min_confidence=2.0).validate()

    def test_config_from_env(self):
        with mock.patch.dict(os.environ, {"VA_MIN_CONFIDENCE": "0.7",
                                          "VA_RETENTION_DAYS": "7"}):
            config = PlatformConfig.from_env()
        self.assertEqual(config.min_confidence, 0.7)
        self.assertEqual(config.retention_days, 7)

    def test_statistics_helpers(self):
        self.assertEqual(median([1, 3, 2]), 2)
        self.assertEqual(median([1, 2, 3, 4]), 2.5)
        self.assertEqual(percentile(list(range(1, 101)), 95), 95)
        self.assertEqual(percentile([], 95), 0.0)

    def test_misc_helpers(self):
        self.assertEqual(slugify("Main Entrance!"), "main-entrance")
        self.assertEqual(list(chunked([1, 2, 3, 4, 5], 2)),
                         [[1, 2], [3, 4], [5]])
        self.assertEqual(human_duration(3661), "1h 1m 1s")
        self.assertEqual(bucket_start(BASE.replace(minute=37), "hour").minute, 0)
        with self.assertRaises(ValueError):
            bucket_start(BASE, "week")


if __name__ == "__main__":
    unittest.main()
