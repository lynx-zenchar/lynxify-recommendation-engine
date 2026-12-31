# Milestone 3 — Audio features and recommendations

## Scope

This is an offline local administration tool. It reads a single catalog from the limited [Milestone 2 pilot](CATALOG.md). It does not expose a service, fetch external data, change Navidrome, start playback or infer the current user's permissions. The ranking function consumes an already eligible pool. A future authenticated API must filter the pool and validate every history track for the requesting user before ranking. Catalog numbers are local SQLite row IDs, not Navidrome IDs.

## Running the pilot

Run these from the project root. The existing ABBA pilot already has all 19 analyses, so repeating the analysis command will find no pending jobs. For a new installation, follow the [benchmark setup](README.md) and catalog instructions first. Rebuild the worker and index together after schema changes.

```sh
docker compose --profile catalog build index worker
docker compose run --rm --entrypoint python worker -m lynxify_engine.engine analyze --folder ABBA --limit 19
docker compose run --rm --entrypoint python worker -m lynxify_engine.engine list --folder ABBA
docker compose run --rm --entrypoint python worker -m lynxify_engine.engine recommend --folder ABBA --history 3 9 15
```

Use IDs from the list command, newest first. Up to three entries influence the musical context and up to 50 affect cooldowns. Optional local preference signals are supplied for a single invocation and are never written to the catalog. For example, append the following to the recommendation command to simulate a strong preference for track 8.

```sh
--preferences '{"8":{"favorite":1,"behavior":1}}'
```

Supported values are numbers in [0,1] for favorite, behavior and artist_relationship. Omit unavailable values. Automatic per-user learning is planned for Milestone 7.

## Analysis and storage

- The SQLite schema advances from v1 to v2 by adding features and tags tables. Existing tracks and work history remain. The default feature key combines the recording digest with `discogs-effnet-bs64-1:segments-v1`. Change this version when preprocessing, model weights or feature semantics change.
- A single ProcessPoolExecutor child uses up to two native inference threads for this development pilot. It checks host conditions between jobs, exits under pressure and leaves unclaimed jobs pending for the next invocation. This is a bounded command, not an always-running queue consumer. The fixed four-model benchmark pool is separate.
- Decode up to 30 seconds of 16 kHz mono audio. Average the model's patch vectors per segment, average the segment vectors and normalize. Store 1,280 little-endian float32 values per recording. Energy is mean square amplitude in dB relative to full scale. It is a level proxy, not a mood prediction.
- Estimate tempo from spectral onset autocorrelation across separate segments at 100 frames per second. Search 60–200 BPM and omit weak estimates. Half- and double-time interpretations are common. Scoring gives partial credit to these relationships. Year is the file's date tag, which may represent a compilation or remaster.
- The worker checks file signatures before and after inference. A single transaction saves measurements and completes a valid job lease. Stale results are rejected. Run the indexer again when files change. The inspector skips unavailable or changed files.

## Ranking

Normalize the mean of the three newest embeddings with weights 50%, 30%, 20%. Renormalize when fewer are available. The audio signal is cosine similarity to that center. The metadata and feature comparisons use the same recency weights over the seeds where each signal exists.

| Signal | Base weight | Comparison |
|---|---:|---|
| Audio | 40 | Nonnegative cosine similarity |
| Genre | 15 | Overlap relative to the smaller set of tags |
| Energy | 10 | Exponential decay over a 6 dB difference |
| Tempo | 10 | Log tempo distance with partial half/double credit |
| Behavior | 10 | Supplied preference |
| Artist relationship | 5 | Supplied affinity |
| Favorite or rating | 5 | Supplied preference |
| Era | 5 | Exponential decay over a 15-year difference |

Missing signals are excluded and weights are rescaled to 100 points per candidate. The points in the output already include the weights. Scores are ranking values, not probabilities. Broad genre tags such as Rock and Pop get one fifth of the usual genre weight when they are the only labels on either side. These are initial heuristics.

Exclude seed recordings and collapse duplicate recording digests. Require cosine similarity of at least 0.45 and at least 80% of the closest candidate's cosine. This provisional filter can return fewer than five songs. Prefer candidates outside the last 50 recordings, three artists and five albums, in that priority order. Update cooldowns as each suggestion is selected. The output lists any relaxed constraints. Individual points are rounded independently.

## Pilot results

All 19 ABBA recordings completed in one attempt each. Each vector occupied 5,120 bytes. All 19 tracks had tempo estimates and energy measurements. A repeated analysis command left the completed queue unchanged. SQLite integrity and foreign-key checks passed.

For Gimme! Gimme! Gimme!, Voulez Vous and Lay All Your Love On Me, newest first, the following were the local results. All candidates were from the same artist and album, so both cooldowns had to relax.

| Recommendation | Cosine | Audio | Genre | Energy | Tempo | Era | Total |
|---|---:|---:|---:|---:|---:|---:|---:|
| The Winner Takes It All | 0.8057 | 47.393 | 4.412 | 10.772 | 11.388 | 7.353 | 81.317 |
| Money, Money, Money | 0.7696 | 45.269 | 4.412 | 8.844 | 11.721 | 7.353 | 77.599 |
| Super Trouper | 0.7256 | 42.683 | 4.412 | 11.698 | 10.455 | 7.353 | 76.601 |
| Knowing Me, Knowing You | 0.7022 | 41.304 | 4.412 | 14.348 | 6.094 | 7.353 | 73.511 |
| Mamma Mia | 0.6484 | 38.143 | 4.412 | 13.898 | 7.530 | 7.353 | 71.335 |

The illustrative preferences above moved Money, Money, Money to first at 81.647. No real listening history was used.

## Cross-artist check

The following reuses the saved Milestone 1 vectors and reads tags for that sample only. It assumes the original sample paths and files are unchanged. There are no tempo, energy or user signals in this check.

```sh
docker compose run --rm -v "$PWD/benchmarks/ranking_review.py:/review.py:ro" --entrypoint python worker /review.py
```

An early run gave overly strong influence to shared Rock tags, placing Steve Vai above closer metal tracks for Lamb of God. The broad-tag adjustment and similarity floor were tuned on these examples. The results below are a sanity check on the same data, not independent validation.

| Query | Top result | Audio | Genre | Era | Total |
|---|---|---:|---:|---:|---:|
| Lamb of God, The Black Dahlia | Machine Head, Clenching the Fists of Dissent | 67.528 | 0 | 9.745 | 77.273 |
| Pantera, 13 Steps to Nowhere | Machine Head, Clenching the Fists of Dissent | 54.531 | 25 | 4.003 | 83.533 |
| Mozart, Piano Quartet K. 478, II | Mozart, Piano Concerto K. 271, II | 75.746 | unavailable | 8.510 | 84.257 |

The Mozart query returned only one track. Dream Theater and Pantera followed Machine Head for Lamb of God. The review compared titles, tags, vectors and score contributions. Human listening tests and independent evaluation on a broader catalog remain outstanding.
