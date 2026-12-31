"""Review M1 vectors with current local metadata, without writing to a catalog."""

import json
from pathlib import Path

import mutagen
import numpy as np

from lynxify_engine.ranking import Track, rank

items = json.loads(Path("/results/sample.json").read_text())
tracks = {}
with np.load("/results/solo1.npz") as vectors:
    for key in vectors.files:
        i = int(key)
        path = Path(items[i]["path"])
        info = mutagen.File(path, easy=True)

        def tag(k, info=info):
            return str((info.get(k) or [""])[0])

        year = tag("date")[:4]
        tracks[i] = Track(
            i,
            key,
            tag("title") or path.stem,
            vectors[key],
            tag("artist"),
            tag("album"),
            tag("genre"),
            int(year) if year.isdigit() else None,
        )
for i in [1, 2, 27]:
    print(
        json.dumps(
            {
                "query": tracks[i].describe(),
                "recommendations": rank(tracks.values(), [tracks[i]]),
            }
        )
    )
