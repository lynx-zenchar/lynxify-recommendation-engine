# Lynxify Recommendation Engine

Lynxify is a self-hosted music recommendation engine for Navidrome and Lynxify Android. It suggests what to play next based on how your music sounds, what you’ve just played, and your listening preferences.
<img width="1853" height="945" alt="image" src="https://github.com/user-attachments/assets/60c83b50-b0a3-46aa-9fb1-003051258784" />
<img width="1855" height="951" alt="image" src="https://github.com/user-attachments/assets/01ad9f94-293f-45d7-ab52-0918772f6bd7" />
<img width="1859" height="955" alt="image" src="https://github.com/user-attachments/assets/915815ec-bd1f-4523-975c-473bf71466e6" />


Yes, ik it's heavily vibed.
## How it works

The analysis worker reads your music files and uses a pretrained Discogs-EffNet model to turn each recording into a 1,280-dimensional vector called an embedding. SQLite stores these embeddings so the engine can reuse them during playback.

When Lynxify requests recommendations, the engine combines the last three songs’ embeddings, giving the newest song the most weight. It compares that vector against eligible recordings using cosine similarity. It then ranks close matches using genre, tempo, energy, era, favorites, and optional listening feedback. Artist and album spacing help keep the queue varied.

## Run with Docker Compose

You’ll need Linux, Docker Compose, curl, and a running Navidrome server. Run commands from the repository root.

1. Edit [compose.yaml](compose.yaml). Mount your Navidrome music folder read-only at `/music`. Set the external network and `NAVIDROME_URL` to match your installation. Remove or replace host IP bindings that don’t belong to your server. Keep localhost for local access.
2. Create or update `.env` with your exact Navidrome username. Set `BENCH_USER` to your numeric UID and GID if they differ from the example.

```dotenv
MUSIC_FOLDER=_library
ENGINE_ADMINS=your_navidrome_username
BENCH_USER=1000:1000
```

3. On a fresh installation, create the data directory, download and verify the model, build the containers, and initialize the catalog. The directory owner must match `BENCH_USER`.

```sh
sudo install -d -o "$(id -u)" -g "$(id -g)" /srv/services/lynxify-engine/data/_library
./benchmarks/setup.sh
docker compose run --rm --entrypoint python worker -c '
from pathlib import Path
from lynxify_engine.catalog import connect
from lynxify_engine.library import identity
with connect("/data/_library/catalog.db") as db:
    db.execute("INSERT OR IGNORE INTO source VALUES(1,?)", (identity(Path("/music")),))
'
```

4. Start the services.

```sh
docker compose up -d --wait api worker
```

5. Open the [dashboard](http://127.0.0.1:8765/), sign in with Navidrome, and select **Analysis → Start full-library analysis**.

## Connect Lynxify Android

Navidrome handles authentication, library permissions, and streaming. The engine matches analyzed recordings to songs the signed-in user can access and returns up to five suggestions.

In **Avatar → Autoplay & Discovery**, enable **Audio similarity**. Use the configured Tailscale address or a trusted HTTPS endpoint reachable from your phone. Android uses your Navidrome credentials to establish an engine session and falls back to local recommendations when unavailable. **Personalized learning** is optional.

[Analysis controls](FULL_LIBRARY.md) · [Music map](MUSIC_MAP.md) · [Personalization](PERSONALIZATION.md) · [API](API.md)

## License

The project’s original code and documentation are available under the [MIT License](LICENSE).

The separately downloaded [Discogs-EffNet model](https://essentia.upf.edu/models/feature-extractors/discogs-effnet/discogs-effnet-bs64-1.json) by Pablo Alonso is licensed under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/).
