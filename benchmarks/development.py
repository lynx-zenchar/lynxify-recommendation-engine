"""Measure actual Kotlin compilation with a silent real-time decode probe."""

import json
import subprocess as sp
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event

from monitor import monitor

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "benchmarks/results"
ANDROID = ROOT.parent.parent / "Kotlin/dev2"
BUILD = [
    "./gradlew",
    "--offline",
    "--no-build-cache",
    ":app:compileDebugKotlin",
    "--rerun-tasks",
]
COMPOSE = ["docker", "compose", "run", "--rm", "-T", "worker"]


def build(label):
    before = time.monotonic()
    with (RESULTS / (label + ".log")).open("x") as log:
        sp.run(
            BUILD, cwd=ANDROID, stdout=log, stderr=sp.STDOUT, check=True, timeout=300
        )
    return time.monotonic() - before


def compare(label, setting):
    name = label + "_" + setting
    path = RESULTS / (name + ".jsonl")
    if path.exists():
        raise FileExistsError(path)
    proc = None
    try:
        if setting != "off":
            # Keep the thread sweep separate from the cross-track trial.
            flags = (
                ["--adaptive", "--threads", "8"]
                if setting == "auto"
                else ["--threads", setting]
            )
            proc = sp.Popen(
                COMPOSE[:-1] + ["--name", "m1-" + name, "worker", name] + flags,
                cwd=ROOT,
            )
            deadline = time.monotonic() + 120
            while True:
                if path.exists():
                    log = path.read_text()
                    if '"infer"' in log or (
                        setting == "auto" and '"allowed": 0' in log
                    ):
                        break
                if proc.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError("analysis failed to start")
                time.sleep(0.25)
        else:
            path.touch(exist_ok=False)
        probe = sp.Popen(COMPOSE + ["playback"], cwd=ROOT)
        started = time.time()
        seconds = build(name)
        finished = time.time()
        if probe.wait(timeout=90):
            raise RuntimeError("playback probe failed")
        if proc and proc.poll() is not None:
            raise RuntimeError("analysis ended early")
        result = {
            "name": name,
            "start": started,
            "end": finished,
            "seconds": seconds,
            "playback": json.loads((RESULTS / "probe.json").read_text()),
        }
        with (RESULTS / "builds.jsonl").open("a") as f:
            print(json.dumps(result), file=f)
        print(name, seconds, flush=True)
    finally:
        if proc and proc.poll() is None:
            sp.run(["docker", "stop", "-t", "2", "m1-" + name], check=True)
            proc.wait(timeout=30)


if __name__ == "__main__":
    label = sys.argv[1]
    if not label.isidentifier():
        sys.exit("expected run label")
    stop = Event()
    with ThreadPoolExecutor(max_workers=1) as pool:
        monitoring = pool.submit(monitor, stop)
        try:
            print("warmup", build(label + "_warmup"), flush=True)
            for setting in ("off", "1", "2", "4", "8", "auto"):
                compare(label, setting)
        finally:
            stop.set()
            monitoring.result()
