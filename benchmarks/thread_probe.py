"""Sample per-thread CPU time inside a running benchmark's primary process."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

name = sys.argv[1]
pid = int(
    subprocess.check_output(["docker", "inspect", "-f", "{{.State.Pid}}", "m1-" + name])
)
root = Path("/proc") / str(pid) / "task"


def ticks():
    result = {}
    for task in root.iterdir():
        try:
            fields = (task / "stat").read_text().rsplit(")", 1)[1].split()
            result[task.name] = int(fields[11]) + int(fields[12])
        except FileNotFoundError:
            continue
    return result


before = ticks()
start = time.monotonic()
time.sleep(8)
after = ticks()
elapsed = time.monotonic() - start
cpu_seconds = sorted(
    [
        (after[i] - before[i]) / os.sysconf("SC_CLK_TCK")
        for i in before.keys() & after.keys()
    ],
    reverse=True,
)
result = {
    "elapsed": elapsed,
    "thread_cpu_seconds": cpu_seconds,
    "cores": sum(cpu_seconds) / elapsed,
}
print(result)
(Path(__file__).parent / "results" / (name + "_threads.json")).write_text(
    json.dumps(result)
)
