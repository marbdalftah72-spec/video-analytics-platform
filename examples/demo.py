"""Runnable example: build a scene, run traffic, print a report.

Run from the project root:  python3 examples/demo.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from video_analytics import VideoAnalyticsAPI  # noqa: E402
from video_analytics.ingestion import synthetic_frames  # noqa: E402


def main() -> None:
    api = VideoAnalyticsAPI()
    api.create_camera("cam-01", "Main Entrance", location="Lobby")
    api.create_zone("zone-lobby", "cam-01", "Lobby",
                    [(0.2, 0.4), (0.8, 0.4), (0.8, 1.0), (0.2, 1.0)],
                    capacity=1, labels=["person"])
    api.create_rule("Lobby over capacity", "count_threshold",
                    zone_id="zone-lobby", cooldown_seconds=10)

    api.pipeline.process_frames(synthetic_frames("cam-01", frames=45))

    print(api.generate_report(fmt="text"))
    print("Open alerts:", api.list_alerts(open_only=True)["total"])
    print("Tracks:", len(api.list_tracks()))
    print("Heatmap:")
    for row in api.heatmap(cols=8, rows=4):
        print(" ", row)


if __name__ == "__main__":
    main()
