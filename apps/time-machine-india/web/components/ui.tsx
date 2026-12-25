"use client";

import Link from "next/link";
import { ReactNode, useState } from "react";

const STATUS_COLORS: Record<string, string> = {
  verified: "good", source_checked: "info", candidate: "muted", rejected: "bad",
  draft: "muted", generating: "info", failed: "bad", pending_approval: "warn", approved: "good",
  scheduled: "info", published: "good", publishing: "info", retry_wait: "warn", cancelled: "muted",
  needs_reauth: "bad", uploading: "info", processing: "info",
  done: "good", running: "info", queued: "muted", skipped: "muted", revoked: "bad",
};

export function Badge({ value, tone }: { value: string; tone?: string }) {
  const t = tone ?? STATUS_COLORS[value] ?? "muted";
  return <span className={`badge ${t}`}>{value.replace(/_/g, " ")}</span>;
}

export function Card({ title, actions, children, className = "" }: { title?: ReactNode; actions?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`card ${className}`}>
      {(title || actions) && (
        <header className="card-h">
          <h3>{title}</h3>
          <div className="row gap">{actions}</div>
        </header>
      )}
      {children}
    </section>
  );
}

export function Kpi({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <div className="kpi">
      <div className="kpi-v">{value}</div>
      <div className="kpi-l">{label}</div>
      {hint && <div className="kpi-h">{hint}</div>}
    </div>
  );
}

export function PageHead({ title, sub, actions }: { title: string; sub?: string; actions?: ReactNode }) {
  return (
    <div className="page-head">
      <div>
        <h1>{title}</h1>
        {sub && <p className="muted">{sub}</p>}
      </div>
      <div className="row gap">{actions}</div>
    </div>
  );
}

export function ErrorBox({ error }: { error?: string }) {
  const [token, setToken] = useState("");
  if (!error) return null;
  const auth = /401|token/i.test(error);
  if (auth) {
    return (
      <div className="alert warn">
        <b>Enter your studio access token</b>
        <p className="small">It was printed at the end of the server install (also in the server's <span className="mono">.env</span> as STUDIO_API_TOKEN). It's saved only in this browser.</p>
        <div className="row gap">
          <input type="password" value={token} onChange={(e) => setToken(e.target.value)} placeholder="STUDIO_API_TOKEN" style={{ maxWidth: 380 }} />
          <button className="btn primary" disabled={!token} onClick={() => { localStorage.setItem("tm_token", token.trim()); window.location.reload(); }}>Unlock studio</button>
        </div>
      </div>
    );
  }
  return (
    <div className="alert bad">
      <pre>{error}</pre>
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>;
}

/** Button that runs an async action, shows busy state and surfaces errors. */
export function ActionButton({ onClick, children, kind = "", confirm, disabled }: {
  onClick: () => Promise<unknown>; children: ReactNode; kind?: string; confirm?: string; disabled?: boolean;
}) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  return (
    <span className="action">
      <button
        className={`btn ${kind}`}
        disabled={busy || disabled}
        onClick={async () => {
          if (confirm && !window.confirm(confirm)) return;
          setBusy(true);
          setErr("");
          try {
            await onClick();
          } catch (e: any) {
            setErr(e.message ?? String(e));
          } finally {
            setBusy(false);
          }
        }}
      >
        {busy ? "Working…" : children}
      </button>
      {err && <span className="err-inline">{err}</span>}
    </span>
  );
}
