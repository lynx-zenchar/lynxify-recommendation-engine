import hashlib
import subprocess
from pathlib import Path
from time import perf_counter

import imageio_ffmpeg
import numpy as np

MODEL = Path("/models/effnet.pb")
SHA = "3ed9af50d5367c0b9c795b294b00e7599e4943244f4cbd376869f3bfc87721b1"


def windows(duration):
    if not np.isfinite(duration) or duration <= 0:
        raise ValueError("invalid duration")
    if duration <= 30:
        return [(0, duration)]
    mid = duration / 2 - 5
    return [
        (min(duration * 0.2 - 5, mid - 10), 10),
        (mid, 10),
        (max(duration * 0.8 - 5, mid + 10), 10),
    ]


def decode(path, start, length):
    cmd = [
        imageio_ffmpeg.get_ffmpeg_exe(),
        "-v",
        "error",
        "-nostdin",
        "-protocol_whitelist",
        "file",
        "-ss",
        str(start),
        "-i",
        str(path),
        "-t",
        str(length),
        "-map",
        "0:a:0",
        "-threads",
        "1",
        "-ar",
        "16000",
        "-ac",
        "1",
        "-f",
        "f32le",
        "-",
    ]
    data = subprocess.check_output(cmd, timeout=30)
    samples = np.frombuffer(data, dtype="<f4")
    if len(samples) < max(1, (length - 0.1) * 16000) or not np.isfinite(samples).all():
        raise ValueError("invalid or truncated audio")
    return samples


def load():
    if hashlib.sha256(MODEL.read_bytes()).hexdigest() != SHA:
        raise ValueError("unexpected model digest")
    from essentia.standard import TensorflowPredictEffnetDiscogs

    return TensorflowPredictEffnetDiscogs(
        graphFilename=str(MODEL), output="PartitionedCall:1", batchSize=64
    )


def normalize(vectors):
    vector = np.mean(vectors, axis=0)
    norm = np.linalg.norm(vector)
    if vector.shape != (1280,) or not np.isfinite(norm) or norm == 0:
        raise ValueError("invalid embedding")
    return vector / norm


def analyze(model, item):
    decoded = inference = 0
    vectors = []
    for start, length in windows(item["duration"]):
        t = perf_counter()
        samples = decode(item["path"], start, length)
        u = perf_counter()
        vectors.append(model(samples).mean(axis=0))
        decoded += u - t
        inference += perf_counter() - u
    return normalize(vectors), decoded, inference
