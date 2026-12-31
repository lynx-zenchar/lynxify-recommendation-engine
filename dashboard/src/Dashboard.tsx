import { useEffect, useState, type ReactNode } from "react";
import {
  LayoutGrid,
  AudioLines,
  Disc3,
  Network,
  Orbit,
  FlaskConical,
  ChartColumn,
  Cpu,
  Users,
  Layers3,
  ScrollText,
  Wrench,
  Settings2,
  LogOut,
  Menu,
  X,
  RefreshCw,
  Play,
  Pause,
  ChevronRight,
  Check,
  Music2,
  Search,
  Timer,
  ArrowRight,
  ShieldCheck,
  Activity,
  Radio,
} from "lucide-react";
import { MusicMap } from "./MusicMap";
import { Analysis, Queue } from "./Analysis";
import { Button } from "@/components/ui/button";
import { Brand, RecordArt } from "./identity";
import type { RequestAPI, Overview, Track, Pick, Settings } from "./types";

const pages = [
  ["Overview", LayoutGrid],
  ["Analysis", AudioLines],
  ["Library", Disc3],
  ["Similarity", Network],
  ["Music map", Orbit],
  ["Song tester", FlaskConical],
  ["Statistics", ChartColumn],
  ["Resources", Cpu],
  ["Users", Users],
  ["Models", Layers3],
  ["Logs", ScrollText],
  ["Maintenance", Wrench],
  ["Settings", Settings2],
] as const;
type Page = (typeof pages)[number][0];
const date = (s: number) => new Date(s * 1000).toLocaleString();
const num = (n: number | null, d = 0) => (n == null ? "—" : n.toFixed(d));
const clean = (k: string) => k.replaceAll("_", " ");
function Panel({
  title,
  children,
  extra,
  className = "",
}: {
  title: string;
  children: ReactNode;
  extra?: ReactNode;
  className?: string;
}) {
  return (
    <section className={"panel " + className}>
      <div className="panelhead">
        <h2>{title}</h2>
        {extra}
      </div>
      {children}
    </section>
  );
}
function Empty({ children }: { children: ReactNode }) {
  return <p className="empty">{children}</p>;
}
function Label({ children }: { children: ReactNode }) {
  return <div className="label">{children}</div>;
}
function Bar({ n }: { n: number }) {
  return (
    <div className="bar">
      <div style={{ width: Math.max(0, Math.min(100, n)) + "%" }} />
    </div>
  );
}
function Stat({
  title,
  value,
  icon,
}: {
  title: string;
  value: ReactNode;
  icon: ReactNode;
}) {
  return (
    <div className="stat">
      <div>
        <Label>{title}</Label>
        <strong>{value}</strong>
      </div>
      {icon}
    </div>
  );
}
function Song({ track }: { track: Track }) {
  return (
    <div className="song">
      <span className="disc">
        <Music2 size={15} />
      </span>
      <div>
        <b>{track.title}</b>
        <small>
          {track.artist} · {track.album}
        </small>
      </div>
    </div>
  );
}

export function Dashboard({
  user,
  api,
  logout,
}: {
  user: string;
  api: RequestAPI;
  logout: () => void;
}) {
  const [mapVersion, reloadMap] = useState(0);
  const [page, change] = useState<Page>("Overview"),
    [menu, toggle] = useState(false);
  const [data, set] = useState<Overview>(),
    [tracks, library] = useState<Track[]>([]),
    [notice, tell] = useState(""),
    [error, fail] = useState(""),
    [busy, pending] = useState(false);
  const [query, search] = useState(""),
    [seed, select] = useState(""),
    [matches, similar] = useState<Pick[]>([]),
    [history, choose] = useState(["", "", ""]),
    [picks, result] = useState<Pick[] | null>(null);
  const [shown, showMore] = useState(100);
  const [minutes, duration] = useState(30),
    [draft, edit] = useState<Settings>(),
    [now, tick] = useState(Date.now() / 1000);
  const go = (p: Page) => {
    change(p);
    toggle(false);
    tell("");
    window.scrollTo(0, 0);
  };
  async function update() {
    const overview = await api<Overview>("admin/overview");
    set(overview);
  }
  async function run(fn: () => Promise<void>) {
    pending(true);
    fail("");
    tell("");
    try {
      await fn();
    } catch (e) {
      fail((e as Error).message);
    } finally {
      pending(false);
    }
  }
  const refresh = () =>
    run(async () => {
      await update();
      const songs = await api<Track[]>("admin/tracks");
      library(songs);
      select((s) => (songs.some((t) => t.id === s) ? s : songs[0]?.id || ""));
      choose((old) =>
        old.map((s, i) =>
          songs.some((t) => t.id === s) ? s : songs[i]?.id || "",
        ),
      );
    });
  useEffect(() => {
    void refresh();
    const timer = setInterval(() => {
      if (!document.hidden) void update().catch((e) => fail(e.message));
    }, 5000);
    const clock = setInterval(() => tick(Date.now() / 1000), 1000);
    return () => {
      clearInterval(timer);
      clearInterval(clock);
    };
  }, []);
  useEffect(() => {
    if (page !== "Similarity" || !seed) return;
    let valid = true;
    similar([]);
    api<Pick[]>("admin/similarity?song=" + encodeURIComponent(seed))
      .then((x) => {
        if (valid) similar(x);
      })
      .catch((e) => {
        if (valid) fail(e.message);
      });
    return () => {
      valid = false;
    };
  }, [page, seed]);
  const mutate = (route: string, body: unknown) =>
    run(async () => {
      const response = await api<{ message: string }>("admin/" + route, body);
      tell(response.message);
      await update();
    });
  const control = (operation: string, minutes = 0) =>
    mutate("control", { operation, minutes });
  function libraryAction(operation: string, selection: number[] = []) {
    const messages: Record<string, string> = {
      start:
        "Scan all of /music and analyze new or missing recordings? Existing analysis will be reused. This can take several hours.",
      all: "Reanalyze every indexed recording, including completed jobs? This can take several hours.",
      watch:
        "Scan the full music folder now and check every two minutes for new audio?",
      scan: "Scan /music and queue new or changed recordings?",
      selected: "Reanalyze " + selection.length + " selected recordings?",
    };
    if (messages[operation] && !confirm(messages[operation])) return;
    void mutate("analysis", { operation, selection, confirm: true });
  }
  function render(d: Overview) {
    if (page === "Music map") return <MusicMap api={api} key={mapVersion} />;
    const s = d.state,
      m = d.metrics,
      jobs = d.jobs,
      total = jobs.length + (d.counts.tracks.settling || 0),
      done = jobs.filter((j) => j.status === "done").length,
      failed = jobs.filter((j) => j.status === "failed").length;
    const progress = total ? (100 * done) / total : 0,
      remaining = Math.max(0, Math.ceil(s.until - now)),
      dev = remaining > 0;
    const status =
      s.worker === "offline"
        ? "Offline"
        : dev
          ? "Development mode"
          : s.paused
            ? "Paused"
            : s.worker;
    const pause = (
      <Button
        variant="outline"
        disabled={busy}
        onClick={() => control(s.paused ? "resume" : "pause")}
      >
        {s.paused ? <Play /> : <Pause />}
        {s.paused ? "Resume" : "Pause"} analysis
      </Button>
    );
    const logs = (count: number) => (
      <div className="rows">
        {d.logs.slice(0, count).map((l, i) => (
          <div className="row" key={i}>
            <span className="flex gap-3 items-center">
              <Activity size={16} color="var(--accent)" />
              <span>
                {l.message}
                <small>{l.actor}</small>
              </span>
            </span>
            <time>{date(l.created)}</time>
          </div>
        ))}
        {!d.logs.length && <Empty>No events recorded yet.</Empty>}
      </div>
    );
    const meter = (
      <div className="meters">
        {[
          [
            "Available memory",
            num(m.available, 1) + " / " + num(m.total, 1) + " GiB",
            (100 * m.available) / m.total,
          ],
          ["CPU pressure", num(m.cpu, 1) + "%", m.cpu],
          ["I/O pressure", num(m.io, 1) + "%", m.io],
          ["Memory pressure", num(m.mem_psi, 1) + "%", m.mem_psi],
        ].map(([name, v, n]) => (
          <div key={name}>
            <div className="line">
              <span>{name}</span>
              <code>{v}</code>
            </div>
            <Bar n={Number(n)} />
          </div>
        ))}
      </div>
    );
    const hist = (kind: "bpm" | "energy_db") => {
      const labels =
        kind === "bpm"
          ? ["<80", "80–99", "100–119", "120–139", "140–159", "160+"]
          : ["<−16", "−16", "−14", "−12", "−10", "−8+"];
      const values = [0, 0, 0, 0, 0, 0];
      for (const t of tracks) {
        const v = t[kind];
        if (v != null)
          values[
            Math.max(
              0,
              Math.min(
                5,
                Math.floor(kind === "bpm" ? (v - 60) / 20 : (v + 18) / 2),
              ),
            )
          ]++;
      }
      return (
        <div className="hist">
          {labels.map((l, i) => (
            <div key={l}>
              <b>{values[i]}</b>
              <span
                style={{
                  height: Math.max(
                    2,
                    (values[i] * 120) / Math.max(...values, 1),
                  ),
                }}
              />
              <small>{l}</small>
            </div>
          ))}
        </div>
      );
    };
    const jump = (p: Page) => (
      <Button size="sm" variant="ghost" onClick={() => go(p)}>
        View <ChevronRight />
      </Button>
    );
    const stats = (
      <div className="stats">
        <Stat icon={<Disc3 />} title="Visible tracks" value={tracks.length} />
        <Stat icon={<Check />} title="Analyzed" value={done} />
        <Stat
          icon={<Layers3 />}
          title="Pending"
          value={jobs.filter((j) => j.status === "pending").length}
        />
        <Stat icon={<Activity />} title="Failed" value={failed} />
      </div>
    );
    const development = (
      <Panel title="Development mode" extra={<Timer size={18} />}>
        <p>
          Finish the current track and free the model memory while you build.
        </p>
        <div className="flex gap-3 flex-wrap items-center mt-5">
          {dev ? (
            <>
              <code>
                {Math.floor(remaining / 60)}m {remaining % 60}s left
              </code>
              <Button disabled={busy} onClick={() => control("development")}>
                End now
              </Button>
            </>
          ) : (
            <>
              <select
                aria-label="Duration"
                value={minutes}
                onChange={(e) => duration(+e.target.value)}
              >
                {[1, 15, 30, 60, 120, 240].map((i) => (
                  <option value={i} key={i}>
                    {i} min
                  </option>
                ))}
              </select>
              <Button
                disabled={busy}
                onClick={() => control("development", minutes)}
              >
                Start timer
              </Button>
            </>
          )}
        </div>
      </Panel>
    );
    const config = draft ?? {
      threads: s.threads,
      processes: d.pipeline.processes,
      reserve: s.reserve,
      weights: s.weights,
    };
    const save = (
      <Button
        disabled={busy || !draft}
        onClick={() =>
          void mutate("settings", config).then(() => edit(undefined))
        }
      >
        Save changes
      </Button>
    );
    const retry = (
      <Button disabled={busy || !failed} onClick={() => control("retry")}>
        <RefreshCw />
        Retry failed ({failed})
      </Button>
    );
    const options = tracks.map((t) => (
      <option key={t.id} value={t.id}>
        {t.title} · {t.artist}
      </option>
    ));
    const table = tracks.filter((t) =>
      [t.title, t.album, t.artist, t.genre]
        .join(" ")
        .toLowerCase()
        .includes(query.toLowerCase()),
    );
    switch (page) {
      case "Overview":
        return (
          <>
            <section className="hero">
              <RecordArt />
              <div>
                <Label>
                  <Radio size={15} /> {d.folder} · Audio analysis
                </Label>
                <h2>
                  {d.pipeline.full && !d.pipeline.last_scan
                    ? "Pilot ready"
                    : progress === 100
                      ? "Library analyzed"
                      : num(progress) + "% analyzed"}
                </h2>
                <p>
                  {done} of {total} recordings complete
                </p>
                <Bar n={progress} />
                {d.pipeline.full && !d.pipeline.last_scan ? (
                  <Button onClick={() => go("Analysis")}>
                    Open analysis <ArrowRight />
                  </Button>
                ) : (
                  <Button onClick={() => go("Song tester")}>
                    Test recommendations <ArrowRight />
                  </Button>
                )}
              </div>
            </section>
            {stats}
            <div className="cols">
              <Panel title="Tempo distribution" extra={jump("Statistics")}>
                {hist("bpm")}
              </Panel>
              <Panel title="Host resources" extra={jump("Resources")}>
                {meter}
              </Panel>
            </div>
            <Panel title="Recent activity" extra={jump("Logs")}>
              {logs(4)}
            </Panel>
          </>
        );
      case "Analysis":
        return (
          <>
            {d.pipeline.full && (
              <Analysis data={d} busy={busy} run={libraryAction} />
            )}
            {stats}
            <div className="cols">
              <Panel
                title="Queue controls"
                extra={<span className="badge">{status}</span>}
              >
                <p>
                  Changes take effect between tracks. Manual pauses stay in
                  place after a timer expires.
                </p>
                <div className="mt-5 flex gap-2 flex-wrap">
                  {pause}
                  {retry}
                </div>
              </Panel>
              {development}
            </div>
            <Queue data={d} busy={busy} run={libraryAction} />
          </>
        );
      case "Resources":
        return (
          <>
            <div className="cols">
              <Panel title="Host resources">{meter}</Panel>
              <Panel title="Worker">
                <div className="row">
                  Status <code>{status}</code>
                </div>
                <div className="row">
                  Memory in use{" "}
                  <code>
                    {s.worker === "offline"
                      ? "—"
                      : num(s.memory / 1048576) + " MiB"}
                  </code>
                </div>
                <div className="row">
                  Host load · 1 min <code>{num(m.load, 2)}</code>
                </div>
                <p>
                  Pressure shows the percentage of time tasks waited for a
                  resource over 10 seconds.
                </p>
              </Panel>
            </div>
            <div className="cols">
              <Panel title="Adaptive limits">
                <p>Worker ceiling · 8 CPUs and 6 GiB RAM</p>
                <label>
                  Maximum parallel processes
                  <select
                    value={config.processes}
                    onChange={(e) =>
                      edit({ ...config, processes: +e.target.value })
                    }
                  >
                    {[1, 2, 3, 4, 5, 6].map((n) => (
                      <option key={n}>{n}</option>
                    ))}
                  </select>
                </label>
                <p>
                  Multiple processes use one inference thread each. The worker
                  reduces concurrency under pressure.
                </p>
                <label>
                  Single-process thread limit
                  <select
                    value={config.threads}
                    onChange={(e) =>
                      edit({ ...config, threads: +e.target.value })
                    }
                  >
                    {[1, 2, 4, 8].map((x) => (
                      <option key={x}>{x}</option>
                    ))}
                  </select>
                </label>
                <label>
                  Minimum available memory · {config.reserve} GiB
                  <input
                    type="range"
                    min="2.5"
                    max="10"
                    step=".5"
                    value={config.reserve}
                    onChange={(e) =>
                      edit({ ...config, reserve: +e.target.value })
                    }
                  />
                </label>
                {save}
              </Panel>
              {development}
            </div>
          </>
        );
      case "Library":
        return (
          <Panel
            title={"Tracks · " + table.length}
            extra={
              <div className="search">
                <Search size={15} />
                <input
                  type="search"
                  placeholder="Search library"
                  value={query}
                  onChange={(e) => {
                    search(e.target.value);
                    showMore(100);
                  }}
                />
              </div>
            }
          >
            <div className="overflow-x-auto">
              <table>
                <thead>
                  <tr>
                    {[
                      "Track",
                      "Genre",
                      "Year",
                      "BPM",
                      "Energy (dB)",
                      "Explore",
                    ].map((k) => (
                      <th key={k}>{k}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {table.slice(0, shown).map((t) => (
                    <tr key={t.id}>
                      <td>
                        <Song track={t} />
                      </td>
                      <td>{t.genre || "—"}</td>
                      <td>{t.year || "—"}</td>
                      <td>{num(t.bpm)}</td>
                      <td>{num(t.energy_db, 1)}</td>
                      <td>
                        <Button
                          variant="ghost"
                          size="icon"
                          aria-label={"Similar to " + t.title}
                          onClick={() => {
                            select(t.id);
                            go("Similarity");
                          }}
                        >
                          <Network />
                        </Button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {table.length > shown && (
              <Button
                variant="outline"
                className="mt-4"
                onClick={() => showMore(shown + 100)}
              >
                Show more tracks
              </Button>
            )}
            {!table.length && <Empty>No matching tracks.</Empty>}
          </Panel>
        );
      case "Similarity":
        return (
          <>
            <Panel title="Choose a recording">
              <select
                aria-label="Recording"
                value={seed}
                onChange={(e) => select(e.target.value)}
              >
                {options}
              </select>
            </Panel>
            <Panel title="Nearest tracks" extra={<Label>Audio cosine</Label>}>
              {matches.map((t) => (
                <div className="row" key={t.id}>
                  <Song track={t} />
                  <div className="similar">
                    <Bar n={t.cosine * 100} />
                    <code>{num(t.cosine, 3)}</code>
                  </div>
                </div>
              ))}
              {!matches.length && <Empty>No neighbors to show.</Empty>}
            </Panel>
          </>
        );
      case "Song tester":
        return (
          <>
            <Panel title="Listening history">
              <p>Choose up to three tracks, starting with the most recent.</p>
              <div className="selectors">
                {["Current · 50%", "Previous · 30%", "Earlier · 20%"].map(
                  (label, i) => (
                    <label key={i}>
                      {label}
                      <select
                        value={history[i]}
                        onChange={(e) => {
                          choose(
                            history.map((h, j) =>
                              i === j ? e.target.value : h,
                            ),
                          );
                          result(null);
                        }}
                      >
                        <option value="">None</option>
                        {options}
                      </select>
                    </label>
                  ),
                )}
              </div>
              <Button
                disabled={busy || !history[0]}
                onClick={() =>
                  run(async () =>
                    result(
                      (
                        await api<{ recommendations: Pick[] }>(
                          "recommendations",
                          { history: history.filter(Boolean) },
                        )
                      ).recommendations,
                    ),
                  )
                }
              >
                <Play />
                Generate recommendations
              </Button>
            </Panel>
            {picks && (
              <Panel title="Recommendations" extra={<Label>Score / 100</Label>}>
                {picks.map((t) => (
                  <details key={t.id}>
                    <summary>
                      <Song track={t} />
                      <strong>{num(t.score, 2)}</strong>
                      <ChevronRight size={16} />
                    </summary>
                    <div className="breakdown">
                      {Object.entries(t.points).map(([k, v]) => (
                        <div key={k}>
                          <Label>{clean(k)}</Label>
                          <code>{num(v, 2)}</code>
                        </div>
                      ))}
                    </div>
                    <p>
                      Cosine {num(t.cosine, 3)} · Relaxed cooldowns{" "}
                      {t.relaxed.join(", ") || "none"}
                    </p>
                  </details>
                ))}
                {!picks.length && (
                  <Empty>
                    No eligible matches above the similarity threshold.
                  </Empty>
                )}
              </Panel>
            )}
          </>
        );
      case "Statistics":
        return (
          <>
            {stats}
            <div className="cols">
              <Panel title="Tempo · BPM">{hist("bpm")}</Panel>
              <Panel title="Energy · dB">{hist("energy_db")}</Panel>
            </div>
            <Panel title="Visible genres">
              {[...new Set(tracks.map((t) => t.genre))].map((g) => (
                <div key={g} className="row">
                  {g || "Untagged"}
                  <code>{tracks.filter((t) => t.genre === g).length}</code>
                </div>
              ))}
            </Panel>
          </>
        );
      case "Models":
        return (
          <Panel title="Embedding versions">
            <p>Active model · {d.version}</p>
            {d.versions.map((v) => (
              <div className="row" key={v.model}>
                <span>
                  {v.model}
                  <small>
                    {v.count} recordings · {num(v.bytes / 1024, 1)} KiB · Last
                    analyzed {date(v.latest)}
                  </small>
                </span>
                <span className="badge">
                  {v.model === d.version ? "Active" : "Stored"}
                </span>
              </div>
            ))}
          </Panel>
        );
      case "Users":
        return (
          <Panel title="Administrators and active sessions">
            <p>
              Engine roles are managed through the server allowlist. Revoking a
              user signs out all of their current sessions.
            </p>
            {d.users.map((u) => (
              <div className="row" key={u.username}>
                <div>
                  {u.username}
                  <small>
                    {u.admin ? "Administrator" : "Listener"} · {u.sessions}{" "}
                    sessions
                  </small>
                </div>
                {u.username !== user && (
                  <Button
                    variant="outline"
                    disabled={!u.sessions || busy}
                    onClick={() => {
                      if (confirm("Revoke sessions for " + u.username + "?"))
                        void mutate("revoke", { username: u.username });
                    }}
                  >
                    Revoke
                  </Button>
                )}
              </div>
            ))}
          </Panel>
        );
      case "Logs":
        return (
          <Panel title="Recent engine events" extra={<Label>Latest 80</Label>}>
            {logs(80)}
          </Panel>
        );
      case "Maintenance":
        return (
          <div className="cols">
            <Panel title="Catalog integrity">
              <p>Check SQLite structure and foreign keys for {d.folder}.</p>
              <Button
                className="mt-5"
                disabled={busy}
                onClick={() => control("check")}
              >
                <ShieldCheck />
                Run checks
              </Button>
            </Panel>
            <Panel title="Failed analysis">
              <p>
                Requeue failed recordings that are still present in the catalog.
              </p>
              <div className="mt-5">{retry}</div>
            </Panel>
          </div>
        );
      case "Settings":
        return (
          <Panel
            title="Recommendation weights"
            extra={
              <Button
                size="sm"
                variant="ghost"
                onClick={() => edit({ ...config, weights: d.defaults })}
              >
                Restore defaults
              </Button>
            }
          >
            <p>
              Relative weights are normalized across available signals. Audio
              must stay above zero.
            </p>
            <div className="weights">
              {Object.entries(config.weights).map(([key, v]) => (
                <label key={key}>
                  <span className="line capitalize">
                    {clean(key)}
                    <code>{v}</code>
                  </span>
                  <input
                    type="range"
                    min={key === "audio" ? 1 : 0}
                    max="100"
                    value={v}
                    onChange={(e) =>
                      edit({
                        ...config,
                        weights: { ...config.weights, [key]: +e.target.value },
                      })
                    }
                  />
                </label>
              ))}
            </div>
            {save}
          </Panel>
        );
    }
  }
  return (
    <div className="shell">
      {menu && (
        <button
          className="scrim"
          aria-label="Close navigation"
          onClick={() => toggle(false)}
        />
      )}
      <aside className={menu ? "open" : ""}>
        <Brand />
        <nav>
          {pages.map(([name, Icon], i) => (
            <div key={name}>
              {[0, 3, 7].includes(i) && (
                <Label>
                  {i === 0 ? "Workspace" : i === 3 ? "Discovery" : "System"}
                </Label>
              )}
              <button
                className={page === name ? "active" : ""}
                onClick={() => go(name)}
              >
                <Icon size={17} />
                {name}
              </button>
            </div>
          ))}
        </nav>
        <div className="profile">
          <div className="avatar">{user[0]?.toUpperCase()}</div>
          <div>
            <b>{user}</b>
            <small>Administrator</small>
          </div>
          <Button
            size="icon"
            variant="ghost"
            aria-label="Sign out"
            onClick={logout}
          >
            <LogOut />
          </Button>
        </div>
      </aside>
      <main>
        <header>
          <Button
            variant="ghost"
            size="icon"
            className="hamburger"
            aria-label="Menu"
            onClick={() => toggle(!menu)}
          >
            {menu ? <X /> : <Menu />}
          </Button>
          <h1>{page}</h1>
          {data && (
            <span className="badge">
              <i className="dot" />
              {data.state.remaining
                ? "Development"
                : data.state.paused
                  ? "Paused"
                  : data.state.worker}
            </span>
          )}
          <Button
            variant="outline"
            size="icon"
            aria-label="Refresh"
            onClick={
              page === "Music map" ? () => reloadMap((v) => v + 1) : refresh
            }
            disabled={busy}
          >
            <RefreshCw className={busy ? "animate-spin" : ""} />
          </Button>
        </header>
        {error && (
          <div className="error" role="alert">
            {error}
          </div>
        )}
        {notice && (
          <div className="notice" role="status">
            {notice}
          </div>
        )}
        {data ? render(data) : !error && <Empty>Loading engine data…</Empty>}
      </main>
    </div>
  );
}
