# Milestone 2 — Persistent library catalog

[Full-library controls and first-run guide](FULL_LIBRARY.md)

## Scope and results at the end of Milestone 2

[Milestone 3](RECOMMENDATIONS.md) subsequently completed the 19 pending jobs.

The limited run indexed the ABBA folder on lynxblue. All 19 files produced metadata, 19 distinct audio fingerprints and 19 pending analysis jobs. A second run and two watch cycles after restart preserved the counts. SQLite integrity and foreign key checks passed. No model inference ran during indexing. The watcher was stopped after verification.

The Docker network override reached Navidrome on its internal port. Authenticated mapping was exercised with a local Subsonic fixture only. No live credentials were available. There are no live IDs in this catalog yet.

## Commands

Run from the project root with Docker Compose. The host data directory is /srv/services/lynxify-engine/data. It must be writable by the container user (default UID and GID 1000). The index service mounts /mnt/hdd1/media/music read-only and does not create a missing host music directory.

```sh
docker compose --profile catalog build index
docker compose run --rm index status --folder ABBA
docker compose run --rm index once --folder ABBA
docker compose run --rm index watch --folder ABBA
```

Use Ctrl+C to stop a foreground watcher. The service is opt-in. A folder is mandatory and must be below /music. Each folder has its own SQLite catalog and lock at /srv/services/lynxify-engine/data/<folder>/. Avoid overlapping scopes since deduplication is local to one catalog. This scoped layout is for the limited pilot. Full-library deployment requires a shared root catalog and an explicit migration or reconciliation plan.

## File lifecycle

- The polling watcher reconciles on startup and five seconds after each pass. This handles missed changes during downtime without a separate event service. A single pass can take longer if many files need decoding.
- A file must remain unchanged for ten seconds before fingerprinting. The one-shot command runs two passes ten seconds apart. Files changing during that window may need another pass. Invalid audio is retried after five minutes or when the file changes.
- New or changed files undergo a full FFmpeg decode for a SHA-256 hash of PCM, keyed with sample rate and channel count. This is separate from the 30-second embedding budget. It adds I/O and processing beyond the Milestone 1 estimate. It detects identical decoded audio, including tag changes and renames. Lossy re-encodes can produce a different hash.
- Jobs are unique per recording and model identifier. The queue supports transactional claims, five-minute leases, restart recovery, delayed retry and a failed state after three reported failures. A replaced or expired lease cannot complete a job. Completed work remains attached to its recording. Milestone 3 will consume jobs and store model outputs.
- Missing tracks are marked as missing. Recordings and work history remain. An empty folder, a changed root device or inode, or failed enumeration blocks automatic removal. Losing at least three paths representing a third of the inventory also blocks removal unless the same audio is retained. Verify the mount and file changes before using `once --folder ABBA --accept-removals` for an intentional mass removal. This flag cannot override a root identity mismatch.

## Optional Navidrome matching

The normal index service has no network. The override joins the existing navidrome_default network without publishing any ports. To enable matching, enter the username in place of USER and the password at the local hidden prompt.

```sh
docker compose -f compose.yaml -f compose.navidrome.yaml run --rm index watch --folder ABBA --navidrome USER
```

The password stays in process memory. No password is written to SQLite or passed as a command-line argument. The local Docker connection uses HTTP and a salted Subsonic authentication token. Use this only on the trusted local network.

The client queries [Subsonic search3](https://opensubsonic.github.io/docs/endpoints/search3/) and accepts a unique exact path or metadata match (see [virtual paths](API.md)) in the first 100 song results for the title. Missing or ambiguous paths remain unmatched. They retry after 30 seconds with exponential backoff up to one hour. Confirmed matches refresh hourly. Searches never request a server scan. Mapping records are scoped by server and account. They do not grant playback authorization. The future API must recheck access before returning recommendations.

## Verification

```sh
docker compose run --rm --entrypoint python index -m unittest discover -s tests -p test_catalog.py -v
```

Tests use temporary WAV files and a loopback HTTP fixture. They exercise copy stability, invalid files, duplicates, audio changes, tags, renames, deletions, model versions, missing or replaced mounts, mass removal, restarts, stale leases, retries, account isolation and delayed matching.
