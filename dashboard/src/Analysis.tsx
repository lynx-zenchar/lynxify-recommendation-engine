import { useState } from "react";
import { Button } from "@/components/ui/button";
import {
  ScanSearch,
  Play,
  ChevronLeft,
  ChevronRight,
  RefreshCw,
  Search,
} from "lucide-react";
import type { Overview } from "./types";

export function eta(hours: number) {
  const minutes = Math.ceil(hours * 60);
  return minutes >= 60
    ? Math.floor(minutes / 60) + "h " + (minutes % 60) + "m"
    : minutes + "m";
}

type Props = {
  data: Overview;
  busy: boolean;
  run: (operation: string, ids?: number[]) => void;
};

export function Analysis({ data, busy, run }: Props) {
  const p = data.pipeline;
  const waiting = data.counts.tracks.settling || 0,
    invalid = data.counts.tracks.invalid || 0;
  const complete = data.jobs.filter((j) => j.status === "done").length;
  const backlog =
    data.jobs.filter((j) => ["running", "pending"].includes(j.status)).length +
    waiting;
  const total = data.jobs.length + waiting;
  const scanning = !!(p.requested || p.scanning);
  const paused = data.state.paused || data.state.remaining > 0;
  const mode = scanning
    ? p.scanning
      ? "Scanning"
      : "Scan queued"
    : paused
      ? "Paused"
      : waiting
        ? "Indexing"
        : p.last_scan
          ? backlog
            ? "Analyzing"
            : "Scanned"
          : "Ready to scan";
  return (
    <section className="panel">
      <div className="panelhead">
        <h2>Full music library</h2>
        <span className="badge">{mode}</span>
      </div>
      <div className="line">
        <strong>
          {!p.last_scan ? "Pilot · " : ""}
          {complete.toLocaleString()} of {total.toLocaleString()} complete
        </strong>
        <code>{total ? Math.floor((100 * complete) / total) : 0}%</code>
      </div>
      <div className="bar my-3">
        <div style={{ width: (total ? (100 * complete) / total : 0) + "%" }} />
      </div>
      <p>
        {p.last_scan
          ? "Last scan attempt · " +
            new Date(p.last_scan * 1000).toLocaleString()
          : "Only the migrated pilot has been indexed. Start a scan to discover the rest of /music."}
      </p>
      {p.problem && (
        <div role="alert" className="error">
          {p.problem}
        </div>
      )}
      <div className="stats my-5">
        {Object.entries({
          "To fingerprint": waiting,
          "Active jobs": p.active + " / " + p.processes,
          "Tracks per hour":
            p.rate > 0 ? Math.round(p.rate).toLocaleString() : "—",
          "Estimated time":
            backlog && !paused && p.rate > 0
              ? "~" + eta(backlog / p.rate)
              : "—",
        }).map(([label, v]) => (
          <div className="stat" key={label}>
            <div>
              <div className="label">{label}</div>
              <strong>{v}</strong>
            </div>
          </div>
        ))}
      </div>
      <div className="flex flex-wrap gap-3">
        <Button disabled={busy || scanning} onClick={() => run("start")}>
          <Play />
          Start full-library analysis
        </Button>
        <Button
          variant="outline"
          disabled={busy || scanning}
          onClick={() => run("scan")}
        >
          <ScanSearch />
          Scan for new music
        </Button>
        <Button
          variant="outline"
          disabled={busy}
          onClick={() => run("missing")}
        >
          Analyze missing only
        </Button>
      </div>
      <div className="row mt-5 flex-wrap">
        <div>
          <b>Automatic analysis</b>
          <small>
            Check for changes every two minutes and analyze new audio.
          </small>
        </div>
        <Button
          variant={p.watch ? "default" : "outline"}
          disabled={busy}
          onClick={() => run(p.watch ? "unwatch" : "watch")}
        >
          {p.watch ? "Disable monitoring" : "Enable monitoring"}
        </Button>
      </div>
      <div className="row flex-wrap">
        <div>
          <b>Reanalyze entire library</b>
          <small>
            Replace stored features for every indexed recording after successful
            analysis.
          </small>
        </div>
        <Button
          variant="outline"
          disabled={busy || !total || !!waiting || scanning}
          onClick={() => run("all")}
        >
          <RefreshCw />
          Reanalyze all
        </Button>
      </div>
      {invalid > 0 && (
        <details>
          <summary>{invalid} files could not be indexed</summary>
          {p.invalid.map((i) => (
            <p className="break-all" key={i.path}>
              {i.path} · {i.error}
            </p>
          ))}
        </details>
      )}
    </section>
  );
}

export function Queue({ data, busy, run }: Props) {
  const [selected, choose] = useState<number[]>([]),
    [page, setPage] = useState(0),
    [query, setQuery] = useState(""),
    [filter, setFilter] = useState("");
  const rows = data.jobs.filter(
    (j) =>
      (!filter || j.status === filter) &&
      (j.title + " " + j.artist).toLowerCase().includes(query.toLowerCase()),
  );
  const last = Math.max(0, Math.ceil(rows.length / 40) - 1),
    current = Math.min(last, page);
  return (
    <section className="panel">
      <div className="panelhead">
        <h2>Recording queue · {rows.length}</h2>
        <div className="flex items-center gap-2 flex-wrap">
          <div className="search">
            <Search size={16} />
            <input
              aria-label="Find recording"
              placeholder="Find recording"
              type="search"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setPage(0);
              }}
            />
          </div>
          <select
            aria-label="Queue status"
            value={filter}
            onChange={(e) => {
              setFilter(e.target.value);
              setPage(0);
            }}
          >
            <option value="">All statuses</option>
            {["pending", "running", "failed", "done"].map((v) => (
              <option key={v}>{v}</option>
            ))}
          </select>
        </div>
      </div>
      {data.pipeline.full && (
        <div className="flex gap-2 mb-4">
          <Button
            variant="outline"
            disabled={busy || !selected.length}
            onClick={() => run("selected", selected)}
          >
            Reanalyze selected ({selected.length})
          </Button>
          {!!selected.length && (
            <Button variant="ghost" onClick={() => choose([])}>
              Clear
            </Button>
          )}
        </div>
      )}
      {rows.slice(current * 40, current * 40 + 40).map((j) => (
        <div className="row" key={j.id}>
          <div className="flex gap-3 items-center">
            {data.pipeline.full && (
              <input
                type="checkbox"
                className="size-4 accent-primary shrink-0"
                aria-label={"Select " + j.title}
                disabled={
                  j.status === "running" ||
                  (!selected.includes(j.id) && selected.length >= 100)
                }
                checked={selected.includes(j.id)}
                onChange={(e) =>
                  choose(
                    e.target.checked
                      ? [...selected, j.id]
                      : selected.filter((i) => i !== j.id),
                  )
                }
              />
            )}
            <div>
              {j.title}
              <small>
                {j.artist} · {j.error || "Attempts · " + j.attempts}
              </small>
            </div>
          </div>
          <span className="badge">{j.status}</span>
        </div>
      ))}
      {!rows.length && <p>No matching recordings.</p>}
      {last > 0 && (
        <div className="row">
          <Button
            size="icon"
            variant="outline"
            aria-label="Previous page"
            disabled={!current}
            onClick={() => setPage(current - 1)}
          >
            <ChevronLeft />
          </Button>
          Page {current + 1} of {last + 1}
          <Button
            aria-label="Next page"
            size="icon"
            variant="outline"
            disabled={current >= last}
            onClick={() => setPage(current + 1)}
          >
            <ChevronRight />
          </Button>
        </div>
      )}
    </section>
  );
}
