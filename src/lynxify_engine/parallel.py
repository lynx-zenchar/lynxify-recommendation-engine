"""Fixed-size comparison of independent tracks versus intra-op threading."""

import json
from concurrent.futures import ProcessPoolExecutor, as_completed

import numpy as np

from . import adaptive
from .dataset import ROOT


def parallel(args, snapshot):
    items = json.loads((ROOT / "sample.json").read_text())[: args.count]
    out = ROOT / args.name
    with out.with_suffix(".jsonl").open("x") as f:

        def record(**data):
            print(json.dumps({**snapshot(), **data}), file=f, flush=True)

        record(workers=args.workers, threads=1)
        vectors = {}
        with ProcessPoolExecutor(
            max_workers=args.workers, initializer=adaptive.initialize, initargs=(1,)
        ) as pool:
            jobs = {
                pool.submit(adaptive.track, item): i for i, item in enumerate(items)
            }
            for job in as_completed(jobs):
                index = jobs[job]
                vector, decode, infer = job.result()
                vectors[str(index)] = vector
                record(index=index, decode=decode, infer=infer)
        np.savez(out.with_suffix(".npz"), **vectors)
        record(event="complete")
        print(len(vectors), "successful tracks")
