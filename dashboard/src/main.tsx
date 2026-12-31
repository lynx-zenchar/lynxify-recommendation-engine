import { useState, useEffect, type FormEvent } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrowRight,
  Eye,
  EyeOff,
  KeyRound,
  UserRound,
  LockKeyhole,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Brand, RecordArt } from "./identity";
import { Dashboard } from "./Dashboard";
import type { RequestAPI } from "./types";
import "./style.css";

async function request<T>(
  path: string,
  body?: unknown,
  token?: string,
): Promise<T> {
  const response = await fetch("/api/v1/" + path, {
    method: body === undefined ? "GET" : "POST",
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: "Bearer " + token } : {}),
    },
    body: JSON.stringify(body),
    signal: AbortSignal.timeout(30000),
  });
  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => ({}));
  if (!response.ok)
    throw Object.assign(new Error(data.detail || "Request failed"), {
      status: response.status,
    });
  return data;
}

function App() {
  const [user, setUser] = useState(""),
    [token, setToken] = useState(""),
    [busy, pending] = useState(false),
    [error, fail] = useState(""),
    [visible, show] = useState(false);
  const clear = () => {
    setUser("");
    setToken("");
    show(false);
  };
  const api: RequestAPI = async <T,>(path: string, body?: unknown) => {
    try {
      return await request<T>(path, body, token);
    } catch (e) {
      if ([401, 403].includes((e as { status: number }).status)) {
        clear();
        fail("Session ended. Sign in as an engine administrator.");
      }
      throw e;
    }
  };
  function logout() {
    void request("auth/logout", {}, token).catch(() => {});
    clear();
  }
  useEffect(() => {
    if (token) {
      const id = setTimeout(logout, 1800000);
      return () => clearTimeout(id);
    }
  }, [token]);
  async function login(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget,
      values = new FormData(form);
    fail("");
    pending(true);
    try {
      const { access_token } = await request<{ access_token: string }>(
        "auth/login",
        Object.fromEntries(values),
      );
      const me = await request<{ username: string; admin: boolean }>(
        "auth/me",
        undefined,
        access_token,
      );
      if (!me.admin) {
        await request("auth/logout", {}, access_token);
        throw new Error("This account has no engine administrator access.");
      }
      setToken(access_token);
      setUser(me.username);
    } catch (e) {
      fail((e as Error).message);
      (form.elements.namedItem("password") as HTMLInputElement).value = "";
    } finally {
      pending(false);
    }
  }
  if (user) return <Dashboard api={api} user={user} logout={logout} />;
  return (
    <div className="login">
      <section className="art">
        <Brand />
        <RecordArt />
        <div className="artlabel">
          <span>LYNXIFY ENGINE</span>
          <span>01 / 01</span>
        </div>
      </section>
      <section className="gate">
        <div className="mobilebrand">
          <Brand />
        </div>
        <form onSubmit={login}>
          <div className="eyebrow">
            <span className="dot" /> ENGINE CONSOLE
          </div>
          <h1>Sign in</h1>
          <p>Use your Navidrome account to continue.</p>
          <label>
            Username
            <div className="field">
              <UserRound />
              <input
                name="username"
                placeholder="Navidrome username"
                autoComplete="username"
                required
                maxLength={128}
              />
            </div>
          </label>
          <label>
            Password
            <div className="field">
              <KeyRound />
              <input
                name="password"
                type={visible ? "text" : "password"}
                required
                placeholder="Enter password"
                autoComplete="current-password"
              />
              <button
                aria-label={visible ? "Hide password" : "Show password"}
                type="button"
                onClick={() => show(!visible)}
              >
                {visible ? <EyeOff /> : <Eye />}
              </button>
            </div>
          </label>
          {error && (
            <div className="error" role="alert">
              {error}
            </div>
          )}
          <Button disabled={busy} className="mt-7 w-full h-12">
            {busy ? "Signing in…" : "Sign in"} <ArrowRight />
          </Button>
          <footer>
            <LockKeyhole size={14} /> Engine administrators only
          </footer>
        </form>
      </section>
    </div>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
