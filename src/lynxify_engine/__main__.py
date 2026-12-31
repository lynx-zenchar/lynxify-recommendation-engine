import argparse
import json
import os
import subprocess
import time

import numpy as np

from .audio import analyze, load
from .dataset import ROOT, select
from .metrics import snapshot


def run(args):
    items = json.loads((ROOT / "sample.json").read_text())[: args.count]
    os.environ.update(
        TF_NUM_INTRAOP_THREADS=str(args.threads),
        TF_NUM_INTEROP_THREADS="1",
        OMP_NUM_THREADS=str(args.threads),
    )
    out = ROOT / args.name
    with out.with_suffix(".jsonl").open("x") as f:

        def record(**data):
            print(json.dumps(dict(**data, **snapshot())), file=f, flush=True)

        record(threads=args.threads)
        start = time.monotonic()
        model = load()
        record(load=time.monotonic() - start)
        vectors = {}
        for i, item in enumerate(items):
            try:
                vec, decode, infer = analyze(model, item)
            except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as e:
                record(index=i, error=str(e))
                continue
            vectors[str(i)] = vec
            record(index=i, decode=decode, infer=infer)
        np.savez(out.with_suffix(".npz"), **vectors)
        print(len(vectors), "successful tracks")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("name")
    concurrency = p.add_mutually_exclusive_group()
    concurrency.add_argument(
        "--workers",
        type=int,
        choices=[2, 3, 4],
        help="fixed single-thread model processes",
    )
    p.add_argument("--adaptive", action="store_true")
    p.add_argument("--drill", action="store_true", help="inject one low-memory reading")
    concurrency.add_argument("--threads", type=int, choices=[1, 2, 4, 8], default=2)
    p.add_argument(
        "--count", type=int, choices=range(1, 101), default=100, metavar="1..100"
    )
    args = p.parse_args()
    if args.workers and (args.drill or args.adaptive):
        p.error("use --workers separately from --adaptive, --drill and --threads")
    if not args.name.isidentifier():
        p.error("use a simple run identifier")
    if args.name == "serve":
        from .service import serve

        serve()
    elif args.name == "select":
        select()
    elif args.name == "playback":
        from .probe import playback

        playback()
    elif args.workers:
        from .parallel import parallel

        parallel(args, snapshot)
    elif args.adaptive or args.drill:
        from .adaptive import adaptive

        adaptive(args, snapshot)
    else:
        run(args)


if __name__ == "__main__":
    main()
