# Milestone 7 — Personalized autoplay

In Lynxify for Android, open **Avatar → Autoplay & Discovery**. Enable **Audio similarity** using your trusted engine, then turn on **Personalized learning**. The switch starts off for each account. Android sends only new playback events after opt-in. Existing local taste scores stay on the device. The engine independently reads favorites and ratings from Navidrome.

## 7A — Feedback API and storage

All calls use the existing [bearer session](API.md). The authenticated Navidrome username selects the account. The server checks visibility before writing, then ignores inaccessible songs at ranking time. No account name is accepted from the event body.

POST `/api/v1/feedback` accepts 1–25 events per request. Use a new UUID per event and preserve it when retrying.

```json
{"events":[{"event_id":"de156e82-bfe7-4a86-8858-7ea6acdc8191","song_id":"navidrome-id","kind":"complete"}]}
```

The response counts accepted events, including acknowledged retries, and unavailable IDs. Unavailable IDs are discarded. SQLite keeps the latest 5,000 accepted events per user, deduplicating UUIDs within that window. Each event stores the username, event ID, song ID, kind and server receipt time. Offline events age from upload. Events on visible songs can contribute after analysis finishes.

POST `/api/v1/recommendations` accepts an optional boolean `personalized` that defaults to true. Android sends false until enabled. False bypasses the event profile while retaining favorites, ratings and session context. POST `/api/v1/feedback/reset` with `{}` clears the signed-in user's stored evidence. No Navidrome data is changed. Other devices can submit further events, including buffered events. Disable learning on those devices first for a clean reset.

## 7B — Playback and recovery

Android buffers the latest 250 events in account-scoped preferences. Playback service updates flush batches asynchronously while online, back off 30 seconds on failure and retain unsent events after restart. Turning off learning or audio similarity clears pending events. **Erase server listening history** requires confirmation, disables learning here and reports whether the server deletion succeeded. The local recommendation reset is separate.

| Event | Detection | Evidence |
|---|---|---:|
| select | Explicit transition to a new nonautomatic track that starts playing | +0.5 |
| replay | Repeat transition or deliberate return to a recent song | +2 |
| complete | At least 90% of duration listened | +1 |
| skip | User changes song before both 30 seconds and 25%, with skip learning enabled | −2 |

The server applies a 90-day half-life. A bounded tanh curve centers unobserved recordings at 0.5 and saturates more gradually for artist evidence. Current session vectors retain the three-track 50/30/20 blend. The existing dashboard weights control behavior, artist relationship, and favorites. Audio eligibility and queue cooldowns still apply.

## 7C — Evaluation

On this machine, a read-only sample of 5,863 ready catalog rows took 62.4 ms median before and 14.6 ms after moving the similarity floor ahead of metadata scoring. Each run ranked three seeds three times with one CPU. This measures the rank function alone, with no event profile, API, or Navidrome overhead. Mozart yielded five Mozart recordings. Lamb of God and Pantera yielded rock and metal matches. This sample cannot establish subjective quality across the catalog.

Run these checks from the Python project with Docker and the Android SDK available.

```sh
docker compose build api
docker run --rm --network none --cpus=1 --memory=512m --entrypoint python lynxify-m1-api -m unittest discover -s tests/api
bash tests/android/check.sh "$HOME/documents/programming/Kotlin/dev2"
docker run --rm -i --network none --cpus=1 --memory=512m -v /srv/services/lynxify-engine/data/_library:/catalog:ro --entrypoint python lynxify-m1-api - /catalog/catalog.db < benchmarks/personalization.py
```

The cross-project test runs the Kotlin client against a disposable API and simulated Navidrome bound to loopback. It checks cold rankings, retries, opposite rankings after feedback, opt-out and reset. Python tests also cover access revocation, bounded retention, rollback, reopen and decay. Android tests simulate offline retry and queue priority.

Device listening remains pending. Compare the same seed before and after feedback with Discovery at 0%, repeat and shuffle off, and the same manual queue. Keep global weights unchanged until evaluating more sessions. Check offline downloads and reconnect with pending feedback before relying on unattended sync.
