# Lynxify Recommendation Engine roadmap

**Status** — Milestones 1 through 8 implemented. The first full scan completed with one silent sample failure. Android device verification and listening tests remain pending. See the [dashboard and verification guide](DASHBOARD.md). See [API operations and verification](API.md). See [Milestone 3 results](RECOMMENDATIONS.md). See [catalog verification and limitations](CATALOG.md). See the [benchmark results and limitations](benchmarks/results/REPORT.md) and [run instructions](README.md). The design choices in [LLM_CONTEXT.md](LLM_CONTEXT.md) are confirmed. This roadmap does not authorize a full library scan or changes to Navidrome.

## Milestone 1 — Audio analysis and performance benchmark

**Goal** — Find a worker configuration that can analyze music on lynxblue while keeping Gradle builds, emulator use and playback responsive. Decide whether Discogs-EffNet is a good starting model before indexing approximately 6,056 tracks.

### Work plan

1. **Build the benchmark environment.** Set up the Python package, locked dependencies, Docker worker, Compose configuration and benchmark CLI. Mount the music library read-only. Keep the benchmark independent of the dashboard and API, with no exposed ports.
2. **Evaluate the model.** Check licensing, CPU compatibility and runtime requirements for [Discogs-EffNet v1](https://essentia.upf.edu/models/feature-extractors/discogs-effnet/discogs-effnet-bs64-1.json). Download and verify the model during setup. Run inference locally without external enrichment.
3. **Select about 100 tracks.** Record a reproducible selection across artists, formats and durations. Include short tracks and document any files that fail validation.
4. **Implement the audio pipeline.** Use FFmpeg to decode 16 kHz mono audio. Center three 10-second windows at 20%, 50% and 80% of each track. Shift windows to avoid overlap on shorter tracks. For tracks under 30 seconds, use the available audio once. Pool each segment's outputs, average the segment vectors and normalize the resulting 1,280-dimensional embedding.
5. **Measure contention.** Compare the runs below under matching conditions. Check host and container metrics separately. Record the hardware, software versions, model version and settings with each run.
6. **Test automatic deferral.** Reduce concurrency under load, pause and unload the model under sustained memory pressure, then resume gradually after 60 stable seconds. Verify that progress continues without repeated pause and resume cycles. Start with monitoring. Consider a Gradle hook only if measurements justify it.
7. **Check recommendation quality.** Inspect nearest neighbors for several varied tracks using cosine similarity. Record listening impressions separately from performance measurements.

### Benchmark comparisons

| Run | What to compare |
| --- | --- |
| Analysis off | Establish Gradle build times and playback behavior with the emulator off and on. |
| Analysis alone | Compare 1, 2, 4 and 8 inference threads on the same sample. |
| Analysis during development | Repeat comparable Gradle builds with and without the emulator while analysis runs. Compare against the corresponding baseline. |
| Adaptive analysis | Check how quickly the worker yields, how much memory it releases and whether it resumes safely. |

Use comparable Gradle tasks and cache states. Report decoding time, model load time, inference time, tracks per hour, peak memory, CPU usage, swap activity, Linux pressure metrics, build slowdown and any playback interruptions.

The current worker ceilings are **8 CPU equivalents and 6 GiB RAM**. The original Milestone 1 runs used a 4 GiB memory limit. Sample host conditions every 5 seconds, accounting for the worker's own usage.

| Available host RAM under low load | Initial target |
| --- | --- |
| Above 8 GiB and low contention | 8 threads |
| Above 6 GiB through 8 GiB | 4 threads |
| 4 to 6 GiB | 2 threads |
| 2.5 to under 4 GiB | 1 thread |
| Below 2.5 GiB or sustained memory pressure | Pause and unload the model |

Heavy CPU or I/O contention can trigger earlier deferral.

### Deliverables and completion criteria

- A reproducible benchmark command and tests for sampling, embedding validation and resource decisions.
- Raw measurements and a readable report in `benchmarks/results/`, including failures, limitations and the effect on Gradle and playback.
- A full-library time estimate based on measured throughput, with assumptions about pauses. The 50.47 hours of sampled source audio is not a wall-clock estimate.
- A recommendation on model suitability, worker limits and whether Gradle integration is warranted. Flag unresolved compatibility or performance issues before proceeding.

**Decision after Milestone 1** — Review the results and agree on operating limits. Defer the full scan until persistent indexing, recovery and audio extraction are ready and the scan is approved.

## Subsequent milestones

### Milestone 2 — Persistent indexing and synchronization

Build the SQLite catalog, durable job queue, read-only filesystem watcher and Navidrome API mapping. Wait for file copies to finish, retry unmatched tracks, reuse unchanged recordings and reconcile after restarts. Guard against mass deletion when the music drive is unavailable.

**Done when** additions, edits, renames, deletions, delayed Navidrome indexing, interrupted jobs and a missing mount have been tested on a limited library without losing valid progress.

### Milestone 3 — Audio features and hybrid recommendations

Integrate the selected model into the worker. Store versioned embeddings and measured features such as tempo and energy. Combine audio similarity, metadata and available preference signals. Weight the last three tracks 50/30/20 from newest to oldest and renormalize shorter histories. Target five suggestions with cooldowns of 50 recordings, three artists and five albums.

**Done when** ranking tests cover missing signals, short histories, duplicates and small candidate pools. Review sample recommendations and their score breakdowns before expanding analysis.

### Milestone 4 — Authenticated API and Navidrome integration

Run FastAPI and the worker as separate Compose services. Verify Navidrome credentials, issue engine sessions and enforce separate administrator permissions. Filter recommendations by each user's playable library. Plan TLS and reverse proxy access for LAN, VPN and public domain use. Begin on loopback only.

**Done when** access tests demonstrate user isolation and administrator restrictions, and the API serves indexed recommendations while the worker is stopped.

### Milestone 5 — Administration dashboard

Build the dark Lynxify dashboard with React, TypeScript, Tailwind CSS and shadcn/ui. Include analysis progress, resource controls, timed development mode, library inspection, similarity exploration, a three-song tester, statistics, users, model versions, settings, logs, retries and maintenance.

**Done when** an administrator can inspect recommendations, pause and resume work, adjust settings, retry failures and verify that timed development mode expires. Regular users cannot perform administrative actions.

### Milestone 5.5 — Full-library indexing and adaptive parallel analysis

Implemented [shared catalog and controls](FULL_LIBRARY.md), process limits, resumable discovery, monitoring, progress reporting and selective reanalysis. The 19 pilot results were migrated. The user explicitly chose to start the full scan from the dashboard personally. The user has started the scan. Automatic monitoring remains a separate opt-in.

### Milestone 6 — Lynxify Android integration

Implemented opt-in audio ranking in Kotlin/dev2. See its README for setup and playback checks. All 34 Android unit tests passed and the debug APK signature was verified. Tests use simulated engine responses. Live Android playback remains unverified.

**Done when** playback and queue tests pass with the engine available, slow, unreachable and offline.

### Milestone 7 — Personalized learning and optimization

Implemented [per-user feedback, Android synchronization and ranking evaluation](PERSONALIZATION.md) in stages 7A–7C. Use skips, completions, replays, manual selections and favorites to update independent user profiles. Keep session context separate from long-term taste. Tune ranking through listening tests and repeat performance, restart and recovery checks.

**Done when** different users can receive distinct rankings for the same context, feedback stays isolated and users with little history still receive useful suggestions.

### Milestone 8 — Interactive music map

Implemented and deployed the [interactive music map](MUSIC_MAP.md) in the web dashboard. It groups existing embeddings, checks Navidrome visibility and supports search, filters, zoom and neighbor inspection.

**Done when** users can explore clusters and inspect eligible tracks without affecting playback or recommendation availability.
