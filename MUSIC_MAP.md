# Milestone 8 — Music map

Open the [dashboard over Tailscale](http://100.93.6.100:8765/) or [on the LAN](http://192.168.1.217:8765/). Sign in as an engine administrator and choose **Discovery → Music map**. Use the dashboard refresh button to fetch a new snapshot after library changes.

## Exploring

- Drag to pan. Use the wheel, pinch or zoom buttons to change scale. **Fit map** restores the overview. With the map focused, arrow keys pan, plus and minus zoom, and Home fits the view.
- Search titles, artists, albums or genres. A group selection narrows the search. Clear the selection to explore the whole map. Select a result to center it.
- Color by audio cluster, genre or artist. The cluster list shows the most frequent available genre tag for each group. Colors repeat in large lists. Select a group to isolate it. Gray unassigned songs are still playable and searchable.
- Select a dot to inspect its metadata and up to five nearest songs. The lines show those relationships. Select a neighbor to follow it. The cosine values come from the original vectors. Projected distances are approximate. Different releases of the same recording may appear next to each other.
- Cluster numbers can change when the library changes. Choosing a track on the map has no effect on playback, recommendations or listening history.

## Implementation and checks

The administrator-only GET /api/v1/admin/music-map route checks the session and current Navidrome visibility on each request. It uses analyzed tracks with unique matches. It returns song metadata, neighbor indices and cosine distances. Paths, recording hashes, listening events and raw vectors stay on the server. Only the latest numeric graph is cached in memory. Its key covers all ordered vector bytes. Matrix work runs in blocks of 128 rows using the existing single-threaded BLAS setting.

A browser worker runs seeded UMAP with up to 16 neighbors, then HDBSCAN on the projection. Tiny libraries below four songs use simple positions. Clustering starts at twelve songs. WebGL draws the points with a 2D canvas fallback. The WebAssembly permission applies to the bundled layout worker only. The view uses the existing API deployment and requires no additional services or model runs.

The test catalog had 5,863 ready track rows. The first graph took 2.59 seconds and a cached call took 0.03 seconds, excluding Navidrome access and transport. Chromium took about four seconds for the layout. The test used a local read-only graph fixture and a disposable login. Actual counts depend on the signed-in account, library changes and successful Navidrome matches.

Run the dashboard build from dashboard with npm run build. Run the API tests from the engine root after building the API image.

```sh
docker compose build api
docker run --rm --network none --cpus=1 --memory=512m --entrypoint python lynxify-m1-api -m unittest discover -s tests/api
```
