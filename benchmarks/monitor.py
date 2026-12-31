"""Host measurements independent of the worker's cgroup, including baseline builds."""

import json
import time
from pathlib import Path

ROOT = Path(__file__).parent / "results"


def read():
    mem = {
        line.split(":")[0]: int(line.split()[1])
        for line in Path("/proc/meminfo").read_text().splitlines()
    }
    stats = Path("/proc/stat").read_text().splitlines()[0].split()[1:9]
    swap = {
        k: int(v)
        for k, v in (
            line.split() for line in Path("/proc/vmstat").read_text().splitlines()
        )
        if k in ("pswpin", "pswpout")
    }
    psi = {
        k: float(Path("/proc/pressure", k).read_text().split()[1][6:])
        for k in ("cpu", "memory", "io")
    }
    return {
        "time": time.time(),
        "available_kib": mem["MemAvailable"],
        "cpu_ticks": list(map(int, stats)),
        "psi10": psi,
        **swap,
    }


def monitor(stop):
    with (ROOT / "host.jsonl").open("a") as f:
        while True:
            print(json.dumps(read()), file=f, flush=True)
            if stop.wait(1):
                break
