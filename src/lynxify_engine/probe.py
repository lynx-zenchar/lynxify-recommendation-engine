"""Measure timing gaps in real-time local decode, with no audio output."""

import itertools
import json
import subprocess
import time

import imageio_ffmpeg

from .dataset import ROOT


def playback():
    item = next(
        t for t in json.loads((ROOT / "sample.json").read_text()) if t["duration"] > 35
    )
    command = [
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-v",
        "error",
        "-nostdin",
        "-re",
        "-i",
        item["path"],
        "-t",
        "30",
        "-map",
        "0:a:0",
        "-progress",
        "pipe:1",
        "-f",
        "null",
        "-",
    ]
    ticks = [time.monotonic()]
    with subprocess.Popen(command, stdout=subprocess.PIPE, text=True) as proc:
        for line in proc.stdout:
            if line.startswith("out_time_us="):
                ticks.append(time.monotonic())
        if proc.wait() or len(ticks) < 3:
            raise RuntimeError("FFmpeg playback probe failed")
    (ROOT / "probe.json").write_text(
        json.dumps(
            {
                "seconds": ticks[-1] - ticks[0],
                "max_gap": max(b - a for a, b in itertools.pairwise(ticks)),
            }
        )
    )
