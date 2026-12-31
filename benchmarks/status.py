"""Read-only progress for running benchmark jobs. No third-party imports."""

import json
from pathlib import Path

root = Path(__file__).parent / "results"
for name in ("solo1", "solo2", "solo4", "solo8", "pool4"):
    log = root / (name + ".jsonl")
    if not log.exists():
        print(name, "pending")
        continue
    rows = [
        json.loads(line) for line in log.read_text().splitlines() if line.endswith("}")
    ]
    done = sum("index" in row for row in rows)
    errors = sum("error" in row for row in rows)
    if done:
        seconds = rows[-1]["time"] - rows[0]["time"]
        print(
            f"{name} {done}/100, {errors} errors, {seconds / done:.2f} s/track, estimated remaining {(100 - done) * seconds / done:.0f} s"
        )
    else:
        print(name, "loading")
builds = root / "builds.jsonl"
if builds.exists():
    for line in builds.read_text().splitlines():
        if line.endswith("}"):
            r = json.loads(line)
            print(r["name"], round(r["seconds"], 1), "s")
