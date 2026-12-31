# Milestone 1 measurements on lynxblue

27 December 2026 · Intel Core 3 100U · 8 logical CPUs · 14 GiB usable RAM · Linux cgroup v2 · Docker 29.1.3 · Python 3.11.18 · FFmpeg 7.0.2 · Essentia TensorFlow 2.1b6.dev1389 · NumPy 1.26.4.

## Sample and methodology

The same 100 tracks from 79 top-level folders were used in each fixed run. The sample includes 96 MP3, two FLAC, one M4A and one WAV, ranging from 23 to 1,341 seconds. Two AppleDouble sidecars with MP3 extensions failed metadata validation and were excluded. This is a broad folder sample with deliberate duration extremes. It is too small for conclusions about rare formats or genres.

The worker decoded mono audio at 16 kHz. It sampled 10 seconds around each of 20%, 50% and 80%, or used all available audio once for tracks under 30 seconds. Each segment was passed separately to Discogs-EffNet v1 with its fixed batch size of 64. The 1,280-value patch outputs were averaged per segment, then across segments and L2 normalized. This benchmark measures the cost of that specific implementation.

## Throughput

Each row includes model startup and 100 tracks. Decode and inference are mean seconds per track. The memory peak is the cgroup high-water mark, including charged filesystem cache. The first run used a four-CPU ceiling and later runs allowed eight. All had a 4 GiB limit. Thread counts are requested TensorFlow intra-op settings. Average cores come from CPU time divided by elapsed time.

| Threads | Seconds | Load s | Decode s | Inference s | Avg cores | Peak MiB | Tracks/h | Hours for 6,056 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 413.31 | 0.745 | 0.146 | 3.979 | 1.01 | 1657 | 871 | 6.95 |
| 2 | 336.83 | 0.727 | 0.073 | 3.287 | 1.54 | 784 | 1069 | 5.67 |
| 4 | 343.15 | 0.730 | 0.075 | 3.349 | 2.47 | 819 | 1049 | 5.77 |
| 8 | 323.69 | 0.754 | 0.074 | 3.155 | 3.95 | 845 | 1112 | 5.45 |

Treat estimates as uninterrupted processing times. Multiply by 1.25 if analysis is paused 20% of the time. Feature extraction, indexing and retries will add overhead. The first pass had colder caches and overlapped brief setup, smoke tests and the deferral drill. Later passes benefited from cached reads. Each configuration was run once, so small differences are inconclusive.

## Recovery

The adaptive controller received a simulated 2 GiB available-memory reading during the second track. It finished that track and shut down its ProcessPoolExecutor in 1.55 seconds from the signal. Cgroup memory fell from 509 to 24 MiB. The executor restarted 63.5 seconds after unloading, after the first healthy sample and a 60-second stability interval. All four indexes completed once in order. This verifies the recovery path with injected pressure. It does not measure behavior during a real host memory emergency.

## Similarity review

| Query | Nearest sample | Cosine |
|---|---|---:|
| Mozart, Piano Quartet K. 478, II | Mozart, Piano Concerto K. 271, II | 0.852 |
| Lamb of God, The Black Dahlia | Pantera, 13 Steps to Nowhere | 0.831 |
| Mudvayne, I.D.I.O.T (live) | Slayer, Cast Down | 0.813 |

The Mozart quartet ranked 82nd of 99 for Lamb of God (0.294) and 80th for Pantera (0.319). In the quartet's own list the score dropped to 0.623 for The Beatles and 0.592 for Samsung after the Mozart concerto. Cosine scores are relative similarities, not probabilities.

These are numerical and metadata checks only. No human listening ratings were collected. Retain Discogs-EffNet as a candidate and test top-five lists in a denser, genre-balanced pool before deciding how much weight to assign it. Compare the hybrid ranking against audio-only results using the same queries. Avoid filling a sparse list with weak matches simply to reach five.

## CPU parallelism

The analysis is dominated by CPU inference. The thread sweep changed TensorFlow's native intra-op setting, with inter-op and OpenBLAS limited to one thread. Linux thread accounting for the model process alone during the eight-thread development test showed 29.24 CPU-seconds over 8.00 wall seconds, or 3.65 cores. This excludes FFmpeg subprocesses. A pool setting does not constrain every auxiliary runtime thread. See bare_8_threads.json and benchmarks/thread_probe.py.

## Android development

Each group used one warm-up followed by one forced offline :app:compileDebugKotlin per setting, with six tasks executed and the Gradle build cache disabled. The same daemon could warm up over time. Compare within each group, with caution about order effects. The existing emulator failed to boot, so the second group used a disposable Android 14 emulator with KVM, two virtual CPUs, 2 GiB guest RAM and no published ports. No APK was installed.

| Analysis | Emulator off | Change | Emulator on | Change |
|---|---:|---:|---:|---:|
| Off | 7.15 s | baseline | 5.54 s | baseline |
| 1 thread | 8.42 s | +17.8% | 7.95 s | +43.4% |
| 2 threads | 8.04 s | +12.5% | 8.00 s | +44.4% |
| 4 threads | 10.23 s | +43.2% | 6.91 s | +24.8% |
| 8 threads | 8.64 s | +20.9% | 7.02 s | +26.6% |
| Adaptive | 8.01 s | +12.2% | 4.03 s | −27.4% |

The adaptive worker used four threads without the emulator. With the emulator it deferred at 2.21 GiB available, resumed after a minute near 2.63 GiB, then unloaded after one track at 1.93 GiB. The build began immediately after unloading. The faster result is consistent with normal timing variation and warming, and does not demonstrate a speedup from the engine.

After this observation the controller was changed to subtract 0.8 GiB from the available-memory reading when deciding whether to start a cold model. This requires at least 3.3 GiB to load and 2.5 GiB to remain loaded. Replaying the captured samples kept the unloaded worker paused. The table records the original live run before this change.

Each build coincided with part of a 30-second silent local FFmpeg decode. The longest gap between nominal half-second progress reports was 0.529 s across the 12 probes. No probe failed. This does not test streaming, actual Android output or audible continuity.

## Four simultaneous tracks

A concurrent.futures.ProcessPoolExecutor with four processes and one TensorFlow inference thread each finished the same 100 tracks in 222.91 s including initialization and shutdown. It averaged 3.96 cores and 1,615 tracks/hour, with a 3,326 MiB cgroup peak, 48 host swap pages moved and zero observed memory PSI. The projected uninterrupted run is **3 h 45 min** for 6,056 tracks, or roughly 4 h 41 min at 80% duty. This run followed the emulator tests, with different cache and host conditions. Model startup was included in elapsed time and was not separately timed for the pool.

The pool took 31% less wall time than the eight-thread single-model run while using nearly four times its peak memory. Each individual inference took longer under contention (8.60 s average per track), but four tracks progressed concurrently. All five configurations produced 100 valid vectors each. Minimum same-track cosine similarity to the one-thread baseline exceeded 0.999998.

## Recommendation

- For unattended throughput, four single-thread processes were fastest among the tested configurations. The user subsequently raised the worker ceiling from 4 GiB to 6 GiB. These measurements predate that change. The fixed pool has no adaptive deferral yet and was not tested alongside Gradle. Before production use, add a governor that can reduce the number of resident models and validate that behavior under development load.
- During development, use one model capped at two inference threads with adaptive deferral. Use an explicit timed pause with the emulator or latency-sensitive builds. The observed slowdowns justify testing an optional expiring Gradle pause request, with builds proceeding if the engine is offline. No hook was installed.
- Keep Discogs-EffNet provisional pending listening tests. No full-library scan was started. Measure indexing overhead and recovery before approving one.
