# Lynxify Recommendation Engine

[Full-library controls and first-run guide](FULL_LIBRARY.md)

[LAN](http://192.168.1.217:8765/) · [Tailscale](http://100.93.6.100:8765/) · [Localhost](http://127.0.0.1:8765/) · [Milestone 5 operations guide](DASHBOARD.md)

See [Milestone 4 API deployment, authentication and endpoint reference](API.md).

See [Milestone 3 audio analysis, recommendation commands and sample scores](RECOMMENDATIONS.md).

See [Milestone 2 catalog operations and test results](CATALOG.md) for indexing and optional Navidrome matching.

## Milestone 1 audio benchmark

Milestone 1 is a local CPU benchmark. It does not run an API, modify Navidrome, index the full library or train a model. See [the roadmap](MILESTONES.md) and [the measured results](benchmarks/results/REPORT.md).

## Run on lynxblue

Requires Linux cgroup v2 with PSI, Docker Compose, curl, and Python 3 with NumPy for the host report. The container uses Python 3.11. Adjust the read-only music mount in compose.yaml for other hosts. Set BENCH_USER to your numeric uid:gid if different from 1000:1000.

Run from the project root. Setup needs internet access. Analysis uses an isolated container with networking disabled.

```sh
./benchmarks/setup.sh
docker compose run --rm --entrypoint python worker -m unittest discover -s tests
# Select only once per dataset. Skip this command for the retained sample.
docker compose run --rm worker select
for t in 1 2 4 8; do
    docker compose run --rm worker "solo$t" --threads "$t"
done
docker compose run --rm worker drill --threads 1 --count 4 --drill
python3 benchmarks/report.py solo4
```

Each run name must be unique. Archive benchmarks/results before recreating a dataset or repeating the whole matrix. Keep sample.json alongside the measurements because the vector keys are sample indexes. Local paths, raw logs and vectors are ignored by Git. The sample uses a fixed seed, up to five metadata probes per top-level folder, one track per eligible folder where possible, and additional formats and duration extremes. It enumerates names under the music mount. Only selected audio is analyzed.

Fixed runs are for controlled measurements and do not defer. Use the following for adaptive operation.

```sh
docker compose run --rm worker adaptive_trial --adaptive --threads 8
```

The adaptive controller checks host memory, CPU, memory and I/O pressure, and swap activity every five seconds. Budget reductions take effect after the current track. Recovery requires 60 stable seconds per step. The drill injects a single low-memory reading into this same path. Adaptive runs retain timings only. Fixed runs also retain normalized vectors.

Python concurrency uses concurrent.futures. ThreadPoolExecutor overlaps metadata reads and runs the host monitor during builds. ProcessPoolExecutor isolates one resident TensorFlow model so shutdown releases its runtime. TensorFlow uses the selected number of intra-op threads. A separate model per CPU thread would multiply memory use.

## Development tests

```sh
./benchmarks/matrix.sh
python3 benchmarks/report.py
```

This uses the sibling Kotlin/dev2 project, its cached Gradle dependencies and a disposable Android 14 emulator with KVM and no published ports. It compiles debug Kotlin with tasks forced and the build cache disabled. It starts the emulator for the second set and removes it on exit. No app installation or account access is needed. A simultaneous 30-second silent FFmpeg decode checks real-time progress. It cannot measure Android audio dropouts.

## Dependencies and model

The [Discogs-EffNet v1 model](https://essentia.upf.edu/models/feature-extractors/discogs-effnet/discogs-effnet-bs64-1.json) by Pablo Alonso is distributed separately by MTG under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). See the [Essentia terms](https://essentia.upf.edu/models.html) before redistribution or commercial use. The setup script checks the SHA-256 pinned from the initial HTTPS download. Model weights stay outside source control.

To update the Python environment deliberately, run uv lock followed by uv export --no-dev --no-emit-project -o requirements.txt and rebuild the image. Docker installs the hashed export.

## Progress and cross-track parallelism

The worker has a shared 6 GiB RAM ceiling across all processes, with container swap disabled and an eight-CPU ceiling. The original benchmark used 4 GiB. The fixed pool supports up to four processes.

Use `python3 benchmarks/status.py` for progress during a run. For the separate throughput experiment run `docker compose run --rm worker pool4 --workers 4` with the emulator stopped and no other benchmark running. Each of four executor processes owns one model with one inference thread. This fixed trial uses more memory and does not adapt to load. Inspect its neighbors using `python3 benchmarks/report.py pool4`.
