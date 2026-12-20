"""Command-line interface.

Examples
--------
    python -m video_analytics demo
    python -m video_analytics demo --frames 60 --format markdown
    python -m video_analytics analyze examples/frames.json --format text
    python -m video_analytics analyze data.csv --export detections.csv
    python -m video_analytics health
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .api import VideoAnalyticsAPI
from .ingestion import synthetic_frames


def build_demo_api(frames: int = 30) -> VideoAnalyticsAPI:
    """A small but complete scene: 2 cameras, zones, rules, traffic."""
    api = VideoAnalyticsAPI()
    api.create_camera("cam-01", "Main Entrance", location="Lobby", fps=15)
    api.create_camera("cam-02", "Parking Gate", location="Gate", fps=10)
    api.create_zone("zone-lobby", "cam-01", "Lobby Center",
                    [(0.2, 0.4), (0.8, 0.4), (0.8, 1.0), (0.2, 1.0)],
                    capacity=1, labels=["person"])
    api.create_zone("zone-road", "cam-01", "Road",
                    [(0.0, 0.2), (1.0, 0.2), (1.0, 0.55), (0.0, 0.55)],
                    labels=["vehicle"])
    api.create_rule("Lobby over capacity", "count_threshold",
                    severity="warning", zone_id="zone-lobby",
                    cooldown_seconds=10)
    api.create_rule("Vehicle on road", "zone_enter", severity="info",
                    zone_id="zone-road", label="vehicle",
                    cooldown_seconds=30)
    api.pipeline.process_frames(synthetic_frames("cam-01", frames=frames))
    api.pipeline.process_frames(
        synthetic_frames("cam-02", frames=max(5, frames // 2), seed=11))
    return api


def _cmd_demo(args: argparse.Namespace) -> int:
    api = build_demo_api(args.frames)
    print(api.generate_report(fmt=args.format))
    if args.save:
        print(f"saved snapshot to {api.save(args.save)}")
    return 0


def _cmd_analyze(args: argparse.Namespace) -> int:
    path = Path(args.input)
    if not path.exists():
        print(f"error: input file not found: {path}", file=sys.stderr)
        return 2
    api = VideoAnalyticsAPI()
    api.create_camera(args.camera, args.camera)
    text = path.read_text(encoding="utf-8")
    suffix = path.suffix.lower()
    if suffix == ".csv":
        result = api.ingest_csv(text)
    elif suffix in {".jsonl", ".ndjson"}:
        result = api.ingest_jsonl(text)
    else:
        result = api.ingest(json.loads(text))
    print(f"ingested: {result}")
    print(api.generate_report(fmt=args.format))
    if args.export:
        Path(args.export).write_text(api.export_detections("csv"),
                                      encoding="utf-8")
        print(f"exported detections to {args.export}")
    if args.save:
        print(f"saved snapshot to {api.save(args.save)}")
    return 0


def _cmd_health(_args: argparse.Namespace) -> int:
    api = build_demo_api(5)
    print(json.dumps(api.health(), indent=2, default=str))
    return 0


def _cmd_metrics(args: argparse.Namespace) -> int:
    api = build_demo_api(args.frames)
    print(json.dumps(api.get_metrics(), indent=2, default=str))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="video-analytics",
        description="Video Analytics Platform — detection, tracking, "
                    "zones, events, alerts, metrics, and reports.")
    sub = parser.add_subparsers(dest="command", required=True)

    demo = sub.add_parser("demo", help="run the synthetic demo scene")
    demo.add_argument("--frames", type=int, default=30)
    demo.add_argument("--format", default="text",
                      choices=["text", "markdown", "html", "json"])
    demo.add_argument("--save", help="save a JSON snapshot to this path")
    demo.set_defaults(func=_cmd_demo)

    analyze = sub.add_parser("analyze", help="analyze a JSON/JSONL/CSV file")
    analyze.add_argument("input")
    analyze.add_argument("--camera", default="cam-01",
                         help="camera id to register before ingestion")
    analyze.add_argument("--format", default="text",
                         choices=["text", "markdown", "html", "json"])
    analyze.add_argument("--export", help="write detections CSV here")
    analyze.add_argument("--save", help="save a JSON snapshot to this path")
    analyze.set_defaults(func=_cmd_analyze)

    health = sub.add_parser("health", help="print platform health as JSON")
    health.set_defaults(func=_cmd_health)

    metrics_cmd = sub.add_parser("metrics", help="print demo metrics as JSON")
    metrics_cmd.add_argument("--frames", type=int, default=30)
    metrics_cmd.set_defaults(func=_cmd_metrics)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except (ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
