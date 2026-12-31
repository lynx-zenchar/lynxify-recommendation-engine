# Milestone 5.5 — Full-library analysis

## Start from the dashboard

1. Open [Tailscale](http://100.93.6.100:8765/) or [LAN](http://192.168.1.217:8765/). Sign in with the engine administrator account. The API uses HTTP, so prefer Tailscale for remote access.
2. Under **Resources**, choose the maximum parallel processes and save if changing the default of four. Use one or two during Android development. **Development mode** temporarily suspends new work. A manual pause remains in effect when a timer expires.
3. Open **Analysis → Start full-library analysis** and confirm. This requests a single walk of the read-only /music mount, indexes new and changed audio, and schedules missing features. The 19 existing pilot recordings are reused when unchanged. Closing the browser or signing out does not stop the worker.
4. Watch the queue, active jobs, tracks per hour and estimated remaining time. The estimate begins after the first completion of a batch. It includes files awaiting fingerprinting as potential tracks, so duplicate recordings and invalid files can change the estimate. A pause or restart resets the rate. The previous benchmark excluded whole-file fingerprinting.
5. Use refresh to reload the account's available tracks. Inspect **Similarity** and **Song tester** as songs become available. The engine calculates similarity on demand. Navidrome must also index a track before it can be served to a user.

## Other actions

- **Scan for new music** checks the entire music directory and schedules newly discovered or changed recordings. It does not force existing completed work to run again.
- **Analyze missing only** schedules already indexed recordings without features for the current model. It does not discover files.
- **Reanalyze selected** accepts up to 100 recording rows from the searchable, paginated queue. **Reanalyze all** covers the indexed library. Both retain existing features until replacements commit. Jobs already in flight are skipped.
- **Enable monitoring** requests a scan now and every two minutes thereafter. Leave this off for one-time processing. Disabling monitoring stops future automatic scans. Already requested work can still finish.
- **Pause analysis** prevents new work after the current tasks finish. Resume and retry controls from Milestone 5 remain available.

## Implementation and recovery

The API and worker share /srv/services/lynxify-engine/data/_library/catalog.db. The local configuration selects MUSIC_FOLDER=_library. This is a catalog name, not a folder to create in the music directory. The worker reads /music. It does not modify audio or request Navidrome scans. The original ABBA database remains separate. Earlier folder-specific CLI examples continue to operate on those separate catalogs.

The migration was performed once with `docker compose run --rm --entrypoint python worker -m lynxify_engine.migrate`. It uses SQLite backup, updates relative paths and root identity, checks source signatures and integrity, and refuses to overwrite the shared catalog. Do not repeat it on this installation.

One background thread handles enumeration and FFmpeg fingerprinting. A concurrent.futures process pool runs inference concurrently with indexing. Multiple model processes use one inference thread each. The single-process thread limit applies with one process. The process limit ranges from one to six, with eight CPU equivalents and 6 GiB total enforced by Docker. CPU, I/O, memory pressure, swap activity and available memory can reduce concurrency. Pressure recovery ramps up after stable intervals. The default of four processes comes from the benchmark. Five and six are optional and have not been benchmarked on the full library.

Scan requests, monitoring and limits persist in SQLite. The worker resumes unsettled files and expired job leases after restart. It verifies root identity, waits for stable files and preserves recording history. A changed mount or bulk removal warning warrants inspection before retrying. The initial pilot is not a measurement of full-drive throughput.

## Validation

A separate catalog and mount combined the known ABBA pilot with six generated noise fixtures. Three processes analyzed the six additions. The 19 existing recordings remained available. Chromium checks exercised full scan, pause, selected reanalysis, process settings, monitoring, missing-only analysis, and five recommendations. The live library was left unscanned with monitoring off.
