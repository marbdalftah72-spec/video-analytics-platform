# CLI Reference

Run from the project root (or install the package for the
`video-analytics` console script):

```bash
python3 -m video_analytics <command> [options]
```

## `demo`

Runs a synthetic two-camera scene (people and a vehicle moving
through zones, with capacity and zone-enter rules) and prints a
report. Deterministic: the same `--frames` always produces the
same scene.

```bash
python3 -m video_analytics demo
python3 -m video_analytics demo --frames 120 --format markdown
python3 -m video_analytics demo --format html > report.html
python3 -m video_analytics demo --save snapshot.json
```

| Option | Default | Meaning |
| --- | --- | --- |
| `--frames N` | 30 | Synthetic frames for the main camera |
| `--format` | `text` | `text`, `markdown`, `html`, or `json` |
| `--save PATH` | — | Also write a JSON snapshot of the store |

## `analyze`

Ingests a detector-output file and prints a report. The format is
chosen by extension: `.csv`, `.jsonl`/`.ndjson`, otherwise JSON.

```bash
python3 -m video_analytics analyze examples/frames.json
python3 -m video_analytics analyze examples/detections.csv --export out.csv
python3 -m video_analytics analyze frames.jsonl --camera cam-07 --format json
```

| Option | Default | Meaning |
| --- | --- | --- |
| `input` | required | File to analyze |
| `--camera ID` | `cam-01` | Camera to register before ingestion |
| `--format` | `text` | Report format |
| `--export PATH` | — | Write kept detections as CSV |
| `--save PATH` | — | Write a JSON snapshot |

Exit code is `2` with an error message on stderr when the input is
missing or invalid.

## `health`

Prints platform health (status, entity counts, pipeline stats) as
JSON, after a short demo run so the numbers are meaningful.

```bash
python3 -m video_analytics health
```

## `metrics`

Prints the demo scene's platform metrics as JSON.

```bash
python3 -m video_analytics metrics --frames 60
```

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Success |
| 2 | Bad input (missing file, validation error, unknown id) |
