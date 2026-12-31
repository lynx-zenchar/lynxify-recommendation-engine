"""Summarize retained measurements and inspect cosine neighbors."""

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent / "results"


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def summarize(path):
    records = rows(path)
    if not records:
        return
    start, end = records[0], records[-1]
    tracks = [r for r in records if "infer" in r]
    duration = end["time"] - start["time"]
    print(path.stem, len(tracks), "tracks, errors:", sum("error" in r for r in records))
    if not tracks:
        return
    rate = 3600 * len(tracks) / duration
    print(f"{duration:.2f}s, {rate:.1f}/hr, 6056 in {6056 / rate:.2f}h")
    print(
        "mean seconds",
        {
            key: round(np.mean([r[key] for r in tracks]).item(), 4)
            for key in ("decode", "infer")
        },
    )
    print(
        "load",
        records[1].get("load", "included in elapsed"),
        "peak MiB",
        round(end["peak"] / 2**20, 1),
        "mean cores",
        round((end["cpu_us"] - start["cpu_us"]) / 1e6 / duration, 2),
        "swap pages",
        end["swap_pages"] - start["swap_pages"],
    )
    print("max PSI", {k: max(r[k] for r in records) for k in ["cpu", "io", "mem_psi"]})


def neighbors(name):
    items = json.loads((ROOT / "sample.json").read_text())
    with np.load(ROOT / (name + ".npz")) as data:
        labels = [Path(items[int(i)]["path"]) for i in data.files]
        matrix = np.stack([data[i] for i in data.files])
    assert np.allclose(np.linalg.norm(matrix, axis=1), 1)
    scores = matrix @ matrix.T
    np.fill_diagonal(scores, -np.inf)

    def label(p):
        return p.parts[2] + " / " + p.stem

    for i, p in enumerate(labels):
        matches = [
            f"{label(labels[j])} ({scores[i, j]:.3f})"
            for j in np.argsort(-scores[i])[:3]
        ]
        print(label(p), "→", ", ".join(matches))


if __name__ == "__main__":
    for path in sorted([*ROOT.glob("solo*.jsonl"), *ROOT.glob("pool*.jsonl")]):
        summarize(path)
    if (ROOT / "builds.jsonl").exists():
        for r in rows(ROOT / "builds.jsonl"):
            print(r["name"], round(r["seconds"], 2), r["playback"])
    if len(sys.argv) > 1:
        neighbors(sys.argv[1])
