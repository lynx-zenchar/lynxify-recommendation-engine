import { memo, useEffect, useMemo, useRef, useState } from "react";
import {
  Focus,
  Minus,
  Plus,
  Search,
  X,
  Orbit,
  ChevronRight,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import type { Track, RequestAPI } from "./types";
import { renderer } from "./mapRenderer";
import "./musicMap.css";

type Point = { x: number; y: number; cluster: number };
type Graph = { songs: Track[]; neighbors: number[][]; distances: number[][] };
type Layout = Graph & { points: Point[] };
type Mode = "cluster" | "artist" | "genre";
const palette = [
  "#b0f77b",
  "#5ad8ec",
  "#fd9e7a",
  "#c19bff",
  "#ffd56a",
  "#f781bd",
  "#64e2b0",
  "#839fff",
  "#e9f58d",
  "#df8777",
  "#69b7fc",
  "#db9ae8",
];
const home = { x: 0, y: 0, z: 1 };
const label = (p: Point) =>
  p.cluster < 0 ? "Unassigned" : "Cluster " + (p.cluster + 1);
const format = (n: number) => n.toLocaleString();
const rgb = (hex: string) =>
  [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);

export const MusicMap = memo(function MusicMap({ api }: { api: RequestAPI }) {
  const [layout, set] = useState<Layout>(),
    [status, report] = useState("Finding nearest recordings…"),
    [error, fail] = useState(""),
    [attempt, retry] = useState(0);
  useEffect(() => {
    let worker: Worker | undefined,
      live = true;
    fail("");
    report("Finding nearest recordings…");
    api<Graph>("admin/music-map")
      .then((graph) => {
        if (!live) return;
        if (!graph.songs.length) {
          report("No analyzed songs are visible to this account.");
          return;
        }
        report("Preparing the audio layout…");
        worker = new Worker(new URL("./map.worker.ts", import.meta.url), {
          type: "module",
        });
        worker.onmessage = ({ data }) => {
          if (data.points) {
            set({ ...graph, points: data.points });
            worker?.terminate();
          } else if (data.error) fail(data.error);
          else
            report(
              data.progress === 100
                ? "Grouping similar recordings…"
                : "Arranging songs · " + data.progress + "%",
            );
        };
        worker.onerror = () =>
          fail("The browser could not load the map worker.");
        worker.postMessage({
          neighbors: graph.neighbors,
          distances: graph.distances,
        });
      })
      .catch((e) => {
        if (live) fail(e.message);
      });
    return () => {
      live = false;
      worker?.terminate();
    };
  }, [api, attempt]);
  if (!layout)
    return (
      <section className="panel mapLoad" role="status">
        <Orbit size={32} />
        {error || status}
        {error && <Button onClick={() => retry(attempt + 1)}>Retry</Button>}
      </section>
    );
  return <Explorer {...layout} />;
});

function Explorer({ songs, points, neighbors, distances }: Layout) {
  const [mode, color] = useState<Mode>("cluster"),
    [query, search] = useState(""),
    [filter, group] = useState(""),
    [selected, select] = useState(-1);
  const [view, move] = useState(home),
    [hover, over] = useState(-1);
  const canvas = useRef<HTMLCanvasElement>(null),
    paint = useRef<ReturnType<typeof renderer> | null>(null);
  const [{ width: w, height: h }, resize] = useState({ width: 1, height: 1 });
  const gestures = useRef(new Map<number, number[]>()),
    drag = useRef(false);
  const { keys, groups, inks } = useMemo(() => {
    const keys = songs.map((s, i) =>
      mode === "cluster" ? label(points[i]) : s[mode]?.trim() || "Unknown",
    );
    const counts = new Map<string, number>();
    for (const key of keys) counts.set(key, (counts.get(key) || 0) + 1);
    const byGenre = new Map<string, Map<string, number>>();
    if (mode === "cluster") {
      keys.forEach((key, i) => {
        const genre = songs[i].genre?.trim();
        if (!genre || key === "Unassigned") return;
        const stats = byGenre.get(key) ?? new Map<string, number>();
        stats.set(genre, (stats.get(genre) ?? 0) + 1);
        byGenre.set(key, stats);
      });
    }
    const groups = [...counts]
      .sort((a, b) => b[1] - a[1])
      .map(([key, count], i) => ({
        key,
        count,
        genre: [...(byGenre.get(key) ?? [])].sort(
          (a, b) => b[1] - a[1],
        )[0]?.[0],
        hex:
          key === "Unassigned" || key === "Unknown"
            ? "#84948c"
            : palette[i % palette.length],
      }));
    const colors = new Map(groups.map((g) => [g.key, rgb(g.hex)]));
    return { keys, groups, inks: keys.map((k) => colors.get(k)!) };
  }, [mode, songs, points]);
  const results = useMemo(() => {
    const q = query.trim().toLowerCase();
    return songs.flatMap((s, i) =>
      (!filter || keys[i] === filter) &&
      (!q ||
        [s.title, s.artist, s.album, s.genre]
          .join(" ")
          .toLowerCase()
          .includes(q))
        ? [i]
        : [],
    );
  }, [songs, keys, filter, query]);
  const [limit, show] = useState(60);
  useEffect(() => {
    show(60);
    move(home);
  }, [filter, query]);
  const visible = useMemo(() => new Set(results), [results]);
  const scale = Math.min(w, h) * 0.9 * view.z;
  const coords = useMemo(
    () =>
      points.map((p) => [
        w / 2 + (p.x - view.x) * scale,
        h / 2 + (p.y - view.y) * scale,
      ]),
    [w, h, points, view, scale],
  );
  const near = selected < 0 ? [] : neighbors[selected].slice(1, 6);
  const size = Math.min(
    13,
    (points.length < 300 ? 8 : 5) * Math.pow(view.z, 0.3),
  );
  function zoom(factor: number, x = w / 2, y = h / 2, dx = 0, dy = 0) {
    move((old) => {
      const z = Math.max(0.65, Math.min(64, old.z * factor)),
        unit = Math.min(w, h) * 0.9;
      return {
        z,
        x: old.x + ((x - w / 2) * (1 / old.z - 1 / z) - dx / old.z) / unit,
        y: old.y + ((y - h / 2) * (1 / old.z - 1 / z) - dy / old.z) / unit,
      };
    });
    over(-1);
  }
  function inspect(i: number, focus = true) {
    select(i);
    over(-1);
    if (focus) move({ x: points[i].x, y: points[i].y, z: Math.max(3, view.z) });
  }
  function clear() {
    select(-1);
    search("");
    group("");
    over(-1);
  }
  useEffect(() => {
    const c = canvas.current!;
    paint.current = renderer(c);
    const observer = new ResizeObserver(() =>
      resize({ width: c.clientWidth, height: c.clientHeight }),
    );
    observer.observe(c);
    return () => observer.disconnect();
  }, []);
  useEffect(() => {
    const c = canvas.current!;
    const wheel = (e: WheelEvent) => {
      e.preventDefault();
      zoom(Math.exp(-e.deltaY * 0.0018), e.offsetX, e.offsetY);
    };
    c.addEventListener("wheel", wheel, { passive: false });
    return () => c.removeEventListener("wheel", wheel);
  }, [w, h]);
  useEffect(() => {
    const c = canvas.current!,
      ratio = Math.min(devicePixelRatio, 2);
    if (
      c.width !== Math.round(w * ratio) ||
      c.height !== Math.round(h * ratio)
    ) {
      c.width = Math.round(w * ratio);
      c.height = Math.round(h * ratio);
    }
    const dots = new Float32Array(points.length * 6);
    const linked = new Set(neighbors[selected]?.slice(0, 6));
    let back = 0,
      front = points.length * 6;
    coords.forEach(([x, y], i) => {
      const on = visible.has(i) || linked.has(i);
      const j = on ? (front -= 6) : (back += 6) - 6;
      dots[j] = x;
      dots[j + 1] = y;
      dots.set(inks[i], j + 2);
      dots[j + 5] = on ? 0.92 : 0.085;
    });
    paint.current?.(dots, size, ratio);
  }, [w, h, coords, visible, size, inks, points, neighbors, selected]);
  function hit(x: number, y: number) {
    let best = -1,
      dist = Math.max(10, size) ** 2;
    for (const i of results) {
      const d = (coords[i][0] - x) ** 2 + (coords[i][1] - y) ** 2;
      if (d < dist) {
        best = i;
        dist = d;
      }
    }
    return best;
  }
  const track = songs[selected],
    cursor = songs[hover];
  function item(i: number, extra?: string) {
    return (
      <button key={i} className="mapItem" onClick={() => inspect(i)}>
        <span>
          <b>{songs[i].title}</b>
          <small>{songs[i].artist || "Unknown artist"}</small>
        </span>
        {extra ? <code>{extra}</code> : <ChevronRight size={15} />}
      </button>
    );
  }
  return (
    <div className="mapBox">
      <div className="mapTools">
        <label className="search">
          <Search size={16} />
          <input
            aria-label="Search music map"
            placeholder="Song, artist, album or genre"
            value={query}
            onChange={(e) => {
              search(e.target.value);
              select(-1);
              over(-1);
            }}
          />
          {query && (
            <button aria-label="Clear search" onClick={() => search("")}>
              <X size={16} />
            </button>
          )}
        </label>
        <label>
          Color by
          <select
            value={mode}
            onChange={(e) => {
              color(e.target.value as Mode);
              group("");
            }}
          >
            <option value="cluster">Audio cluster</option>
            <option value="genre">Genre</option>
            <option value="artist">Artist</option>
          </select>
        </label>
        <code>
          {format(results.length)} / {format(songs.length)} songs
        </code>
      </div>
      <div className="mapSplit">
        <div className="mapStage">
          <canvas
            ref={canvas}
            aria-label="Music map. Drag to pan, scroll or pinch to zoom. Use search to select a song."
            tabIndex={0}
            onKeyDown={(e) => {
              if (e.key === "+" || e.key === "=") zoom(1.5);
              else if (e.key === "-") zoom(1 / 1.5);
              else if (e.key === "Home") move(home);
              else if (e.key === "Escape") clear();
              else if (e.key.startsWith("Arrow"))
                zoom(
                  1,
                  w / 2,
                  h / 2,
                  e.key === "ArrowLeft" ? 60 : e.key === "ArrowRight" ? -60 : 0,
                  e.key === "ArrowUp" ? 60 : e.key === "ArrowDown" ? -60 : 0,
                );
              else return;
              e.preventDefault();
            }}
            onPointerDown={(e) => {
              e.currentTarget.setPointerCapture(e.pointerId);
              gestures.current.set(e.pointerId, [
                e.nativeEvent.offsetX,
                e.nativeEvent.offsetY,
              ]);
              drag.current = gestures.current.size > 1;
            }}
            onPointerMove={(e) => {
              const { offsetX: x, offsetY: y } = e.nativeEvent,
                g = gestures.current,
                old = g.get(e.pointerId);
              if (!old) {
                over(hit(x, y));
                return;
              }
              const dx = x - old[0],
                dy = y - old[1];
              if (!drag.current && Math.hypot(dx, dy) < 4) return;
              drag.current = true;
              g.set(e.pointerId, [x, y]);
              const other = [...g].find(([id]) => id !== e.pointerId)?.[1];
              if (other)
                zoom(
                  Math.hypot(x - other[0], y - other[1]) /
                    Math.max(
                      1,
                      Math.hypot(old[0] - other[0], old[1] - other[1]),
                    ),
                  (x + other[0]) / 2,
                  (y + other[1]) / 2,
                  dx / 2,
                  dy / 2,
                );
              else zoom(1, x, y, dx, dy);
            }}
            onPointerUp={(e) => {
              gestures.current.delete(e.pointerId);
              if (!drag.current)
                inspect(
                  hit(e.nativeEvent.offsetX, e.nativeEvent.offsetY),
                  false,
                );
            }}
            onPointerCancel={(e) => gestures.current.delete(e.pointerId)}
            onPointerLeave={() => over(-1)}
          />
          <svg className="mapOverlay" width={w} height={h} aria-hidden="true">
            {track &&
              near.map((i) => (
                <line
                  key={i}
                  x1={coords[selected][0]}
                  y1={coords[selected][1]}
                  x2={coords[i][0]}
                  y2={coords[i][1]}
                  stroke="#dbffbb"
                  strokeOpacity=".55"
                  strokeDasharray="4 4"
                />
              ))}
            {[...new Set([...near, hover, selected])]
              .filter((i) => i >= 0)
              .map((i) => (
                <circle
                  key={i}
                  cx={coords[i][0]}
                  cy={coords[i][1]}
                  r={size / 2 + (i === selected ? 7 : 3)}
                  stroke={i === selected ? "#b0f77b" : "white"}
                  strokeWidth={i === selected ? 3 : 1}
                  fill="none"
                />
              ))}
          </svg>
          {cursor && (
            <div
              className="mapTip"
              style={{
                left: Math.max(4, Math.min(w - 222, coords[hover][0] + 14)),
                top: Math.max(5, coords[hover][1] - 75),
              }}
            >
              <b>{cursor.title}</b>
              <small>{cursor.artist}</small>
            </div>
          )}
          <div className="mapZoom">
            <Button
              size="icon"
              variant="outline"
              aria-label="Zoom in"
              onClick={() => zoom(1.6)}
            >
              <Plus />
            </Button>
            <Button
              size="icon"
              variant="outline"
              aria-label="Zoom out"
              onClick={() => zoom(1 / 1.6)}
            >
              <Minus />
            </Button>
            <Button
              size="icon"
              variant="outline"
              aria-label="Fit map"
              onClick={() => move(home)}
            >
              <Focus />
            </Button>
            <code>{view.z.toFixed(1)}×</code>
          </div>
        </div>
        <section
          className="panel mapInfo"
          aria-label="Map details"
          key={selected + ":" + query + ":" + filter}
        >
          {(track || filter || query) && (
            <div className="flex justify-between items-center">
              <div className="label">{track ? "Selected song" : "Matches"}</div>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => (track ? select(-1) : clear())}
              >
                {track ? "Back" : "Clear"}
                <X />
              </Button>
            </div>
          )}
          {track ? (
            <>
              <h2>{track.title}</h2>
              <p>
                {track.artist} · {track.album}
              </p>
              <small>
                {[
                  track.genre,
                  track.year,
                  track.bpm && Math.round(track.bpm) + " BPM",
                  label(points[selected]),
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </small>
              <div className="label">Nearest songs · cosine</div>
              {near.map((i, j) =>
                item(i, (1 - distances[selected][j + 1]).toFixed(3)),
              )}
              {!near.length && <p>No other visible songs.</p>}
            </>
          ) : query || filter ? (
            <>
              {filter && (
                <button className="mapClear" onClick={() => group("")}>
                  {filter} ×
                </button>
              )}
              {results.slice(0, limit).map((i) => item(i))}
              {!results.length && (
                <p>No matches. Try another search or clear the filter.</p>
              )}
              {results.length > limit && (
                <Button variant="outline" onClick={() => show(limit + 60)}>
                  Show more · {format(results.length - limit)} left
                </Button>
              )}
            </>
          ) : (
            <>
              <h2>
                {mode === "cluster"
                  ? "Audio clusters"
                  : mode === "genre"
                    ? "Genres"
                    : "Artists"}
              </h2>
              <p>
                Select a group to highlight its songs or a dot to see its
                closest matches.
              </p>
              {groups.map((g) => (
                <button
                  key={g.key}
                  className="mapItem"
                  onClick={() => {
                    group(g.key);
                    move(home);
                  }}
                >
                  <i style={{ background: g.hex }} />
                  <span>
                    <b>{g.key}</b>
                    {g.genre && (
                      <small title={"Most common genre: " + g.genre}>
                        {g.genre}
                      </small>
                    )}
                  </span>
                  <code>{format(g.count)}</code>
                </button>
              ))}
            </>
          )}
        </section>
      </div>
      <small>
        Drag to pan · Scroll or pinch to zoom · Each dot is a song. Map
        distances are approximate. Neighbors use the original audio vectors.
      </small>
    </div>
  );
}
