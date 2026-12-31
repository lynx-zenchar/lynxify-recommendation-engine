import json
import random
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import mutagen

ROOT = Path("/results")


def inspect_group(files):
    rows = []
    failures = []
    for path in files:
        try:
            track = mutagen.File(path)
            if (
                track is None
                or not hasattr(track.info, "length")
                or track.info.length <= 0
            ):
                raise ValueError("missing or invalid duration")
            rows.append({"path": str(path), "duration": track.info.length})
        except (OSError, ValueError, mutagen.MutagenError) as exc:
            failures.append([str(path), str(exc)])
    return rows, failures


def select():
    if (ROOT / "sample.json").exists():
        raise FileExistsError("Archive the previous results before selecting again")
    rng = random.Random(6056)
    groups = []
    failures = []
    candidates = []
    for artist in sorted(Path("/music").iterdir()):
        if not artist.is_dir():
            continue
        files = sorted(
            p
            for p in artist.rglob("*")
            if p.suffix.lower()
            in {".mp3", ".flac", ".ogg", ".m4a", ".opus", ".wav", ".aac"}
        )
        rng.shuffle(files)
        candidates.append(files[:5])
    with ThreadPoolExecutor(max_workers=2) as pool:
        for rows, errors in pool.map(inspect_group, candidates):
            failures.extend(errors)
            if rows:
                groups.append(rows)
    rng.shuffle(groups)
    selected = [g.pop() for g in groups][:100]
    remaining = [r for g in groups for r in g]
    formats = {Path(r["path"]).suffix for r in selected}
    for r in sorted(remaining, key=lambda r: r["duration"]):
        ext = Path(r["path"]).suffix
        if len(selected) < 100 and ext not in formats:
            selected.append(r)
            formats.add(ext)
    rest = sorted(
        [r for r in remaining if r not in selected], key=lambda r: r["duration"]
    )
    n = min(100 - len(selected), len(rest))
    selected.extend(rest[: n // 2] + rest[len(rest) - (n - n // 2) :])
    if not selected:
        raise RuntimeError("no samples")
    for name, data in [("sample", selected), ("invalid", failures)]:
        (ROOT / (name + ".json")).write_text(json.dumps(data, indent=2))
    print(len(selected), formats, len(failures))
