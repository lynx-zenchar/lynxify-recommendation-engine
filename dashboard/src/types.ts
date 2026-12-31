export type Track = {
  id: string;
  title: string;
  artist: string;
  album: string;
  genre: string;
  year: number | null;
  energy_db: number;
  bpm: number | null;
};
export type Pick = Track & {
  cosine: number;
  score: number;
  points: Record<string, number>;
  relaxed: string[];
};
export type Settings = {
  threads: number;
  processes: number;
  reserve: number;
  weights: Record<string, number>;
};
export type Overview = {
  folder: string;
  version: string;
  versions: { model: string; count: number; latest: number; bytes: number }[];
  pipeline: {
    requested: number;
    watch: number;
    last_scan: number;
    processes: number;
    active: number;
    rate: number;
    problem: string;
    full: boolean;
    scanning: number;
    invalid: { path: string; error: string }[];
  };
  state: Settings & {
    worker: string;
    remaining: number;
    paused: boolean;
    memory: number;
    until: number;
    heartbeat: number;
  };
  counts: Record<string, Record<string, number>>;
  logs: { actor: string; message: string; created: number }[];
  jobs: {
    id: number;
    artist: string;
    title: string;
    status: string;
    error: string | null;
    attempts: number;
    due: number;
  }[];
  users: { username: string; admin: boolean; sessions: number }[];
  metrics: {
    time: number;
    available: number;
    total: number;
    load: number;
    cpu: number;
    io: number;
    mem_psi: number;
  };
  defaults: Record<string, number>;
};
export type RequestAPI = <T>(path: string, body?: unknown) => Promise<T>;
