import time
from pathlib import Path

CG = Path("/sys/fs/cgroup")


def snapshot():
    def read(name):
        return (CG / name).read_text()

    vm = dict(line.split() for line in Path("/proc/vmstat").read_text().splitlines())
    mem = {
        line.split(":")[0]: int(line.split()[1])
        for line in Path("/proc/meminfo").read_text().splitlines()
    }
    return dict(
        time=time.time(),
        cpu_us=int(read("cpu.stat").split()[1]),
        memory=int(read("memory.current")),
        peak=int(read("memory.peak")),
        available=mem["MemAvailable"] / 1048576,
        swap_pages=int(vm["pswpin"]) + int(vm["pswpout"]),
        **{
            k: float(Path("/proc/pressure", k).read_text().split()[1][6:])
            for k in ("cpu", "io")
        },
        mem_psi=float(Path("/proc/pressure/memory").read_text().split()[1][6:]),
    )
