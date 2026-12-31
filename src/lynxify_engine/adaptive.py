"""Use a disposable executor to release the TensorFlow runtime on deferral."""

import json
import os
import subprocess
import time
from concurrent.futures import ProcessPoolExecutor, wait

from .audio import analyze, load
from .dataset import ROOT
from .governor import Governor, budget

_model = None


def initialize(threads):
    global _model
    os.environ.update(
        TF_NUM_INTRAOP_THREADS=str(threads),
        TF_NUM_INTEROP_THREADS="1",
        OMP_NUM_THREADS=str(threads),
    )
    _model = load()


def track(item):
    return analyze(_model, item)


def measure(item):
    _, decode, infer = track(item)
    return {"decode": decode, "infer": infer}


def adaptive(args, snapshot):
    items = json.loads((ROOT / "sample.json").read_text())[: args.count]
    previous = snapshot()
    governor = Governor(min(args.threads, budget(previous, loaded=False)))
    executor = future = None
    threads = index = 0
    injected = False
    check = 0
    with (ROOT / (args.name + ".jsonl")).open("x") as log:

        def record(**row):
            print(json.dumps({**snapshot(), **row}), file=log, flush=True)

        try:
            while index < len(items):
                now = time.monotonic()
                if now >= check:
                    metrics = snapshot()
                    rate = (metrics["swap_pages"] - previous["swap_pages"]) / max(
                        0.1, metrics["time"] - previous["time"]
                    )
                    previous = metrics
                    target = min(
                        args.threads, budget(metrics, rate, loaded=executor is not None)
                    )
                    if args.drill and index and not injected:
                        target = budget(dict(metrics, available=2))
                        injected = True
                        record(event="simulated low memory")
                    governor.update(target, now)
                    record(event="sample", target=target, allowed=governor.current)
                    check = now + 5
                if future is None:
                    if executor and threads != governor.current:
                        executor.shutdown(wait=True, cancel_futures=True)
                        executor = None
                        record(event="unloaded")
                    if not governor.current:
                        time.sleep(max(0, check - time.monotonic()))
                        continue
                    if executor is None:
                        threads = governor.current
                        # One resident model. TensorFlow handles parallel inference.
                        executor = ProcessPoolExecutor(
                            max_workers=1, initializer=initialize, initargs=(threads,)
                        )
                        record(event="start", threads=threads)
                    future = executor.submit(measure, items[index])
                wait([future], timeout=max(0, check - time.monotonic()))
                if future.done():
                    try:
                        record(index=index, **future.result())
                    except (ValueError, OSError, subprocess.SubprocessError) as e:
                        record(index=index, error=str(e))
                    index += 1
                    future = None
        finally:
            if executor:
                executor.shutdown(wait=True, cancel_futures=True)
