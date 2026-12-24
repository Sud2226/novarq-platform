"use client";

import Link from "next/link";
import { ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { api, fmtDate, fmtNum, useApi } from "@/lib/api";
import { ActionButton, Badge, Card, ErrorBox } from "@/components/ui";

const BASE = "/api/integrations/instagram";

const STATUS_TONE: Record<string, string> = {
  connected: "good", awaiting_authorization: "info", credentials_saved: "info", configuration_incomplete: "warn",
  not_configured: "muted", validation_failed: "bad", token_expired: "bad", reauthorization_required: "bad", integration_error: "bad",
};
const ACCT_TONE: Record<string, string> = { connected: "good", token_expired: "bad", reauthorization_required: "bad", error: "bad", disconnected: "muted" };
const PERM_TONE: Record<string, string> = { verified: "good", granted: "info", missing: "bad", unknown: "muted" };
const PERM_LABEL: Record<string, string> = { verified: "verified live", granted: "granted at login", missing: "missing", unknown: "not checked" };
const VALIDATION_LABEL: Record<string, string> = {
  never: "Not validated yet", app_recognised: "App ID recognised by Meta", verified: "Verified by Meta",
  rejected: "Rejected by Meta", error: "Meta didn't give a clear answer",
};

type StepState = "done" | "current" | "todo" | "failed";

export default function InstagramIntegration() {
  const cfg = useApi(`${BASE}/config`);
  const st = useApi(`${BASE}/status`);
  const [flash, setFlash] = useState<{ tone: string; msg: string }[]>([]);
  const [test, setTest] = useState<any>(null);
  const [registered, setRegistered] = useState(false);

  useEffect(() => {
    const q = new URLSearchParams(window.location.search);
    const f: { tone: string; msg: string }[] = [];
    if (q.get("connected")) f.push({ tone: "good", msg: `Connected @${q.get("connected")}. Run Test connection to verify publishing permissions.` });
    if (q.get("warning")) f.push({ tone: "warn", msg: q.get("warning")! });
    if (q.get("error")) f.push({ tone: "bad", msg: `Instagram connection failed: ${q.get("error")}` });
    if (f.length) {
      setFlash(f);
      window.history.replaceState(null, "", window.location.pathname);
    }
    try { setRegistered(localStorage.getItem("tm_ig_uri_registered") === "1"); } catch {}
  }, []);

  const reload = () => { cfg.reload(); st.reload(); };
  const c = cfg.data, s = st.data;
  const accounts: any[] = s?.accounts ?? [];
  const active = accounts.filter((a) => a.active);
  const lastTest = test ?? s?.last_test;

  const steps = useMemo(() => {
    if (!c || !s) return null;
    const creds = !!c.app_id && c.app_secret_configured && !!c.config_id && !c.secret_error;
    const v = c.validation?.status;
    const validated = v === "app_recognised" || v === "verified";
    const anyConnected = active.length > 0;
    const healthy = active.some((a) => a.status === "connected");
    const raw: StepState[] = [
      creds ? "done" : "todo",
      creds ? "done" : "todo",
      creds ? "done" : c.secret_error ? "failed" : "todo",
      validated ? "done" : v === "rejected" ? "failed" : "todo",
      validated || anyConnected ? "done" : "todo",
      anyConnected || registered ? "done" : "todo",
      anyConnected ? "done" : "todo",
      healthy ? "done" : anyConnected ? "failed" : "todo",
      lastTest?.ok ? "done" : lastTest && lastTest.ok === false ? "failed" : "todo",
    ];
    const cur = raw.findIndex((x) => x !== "done");
    return raw.map((x, i) => (i === cur && x === "todo" ? "current" : x)) as StepState[];
  }, [c, s, active, registered, lastTest]);

  if (cfg.error || st.error) return <><Head /><ErrorBox error={cfg.error || st.error} /></>;
  if (!c || !s || !steps) return <><Head /><div className="skeleton" /><div className="skeleton" /></>;

  const current = steps.findIndex((x) => x === "current" || x === "failed");
  const def = active.find((a) => a.is_default);

  return (
    <>
      <Head />
      {flash.map((f, i) => <div key={i} className={`alert ${f.tone}`}>{f.msg}</div>)}

      <section className="card hero">
        <div>
          <div className="hero-status">
            <span className={`dot ${STATUS_TONE[s.status] ?? "muted"}`} />
            <span className="label" data-testid="ig-status">{s.label}</span>
            <span className="src-tag">credentials: {c.source === "none" ? "not set" : c.source}</span>
          </div>
          <div className="muted" style={{ marginTop: 6 }}>{s.detail}</div>
          <div className="next">{s.next_step}</div>
          <div className="hero-meta">
            <span>Accounts <b>{active.length}</b></span>
            <span>Default <b>{def ? `@${def.username}` : "—"}</b></span>
            <span>Meta check <b>{VALIDATION_LABEL[c.validation?.status ?? "never"]}</b>{c.validation?.validated_at && ` · ${fmtDate(c.validation.validated_at)}`}</span>
            <span>API <b>{c.api_version}</b></span>
          </div>
        </div>
        <div className="row gap">
          <ActionButton kind="primary" disabled={!active.length} onClick={async () => { setTest(await api(`${BASE}/test`, { method: "POST", json: {} })); reload(); }}>
            Test connection
          </ActionButton>
        </div>
      </section>

      {!c.encryption_ready && (
        <div className="alert bad"><b>APP_SECRET_KEY is missing on the server.</b> Secrets and tokens can't be stored encrypted until it is set in the server's <span className="mono">.env</span> (the installer creates it). This is the one value that must stay in the environment.</div>
      )}

      <div className="steps">
        <Step n={1} state={steps[0]} open={current === 0} title="Create or select a Meta developer app" sub="A Business-type app in Meta for Developers">
          <ol>
            <li>Open <a href="https://developers.facebook.com/apps" target="_blank" rel="noreferrer">developers.facebook.com/apps</a> and sign in with the Facebook account that manages your business.</li>
            <li>Choose <b>Create app</b>. Pick the use case for managing messaging and content on Instagram. If you're asked for an app type, choose <b>Business</b>. Or open an existing app.</li>
            <li>Keep the app in <b>Development</b> mode while you set it up. Only people with a role on the app can connect it.</li>
          </ol>
        </Step>

        <Step n={2} state={steps[1]} open={current === 1} title="Set up Unified login in Meta" sub="Create a login configuration, add your account as a tester">
          <ol>
            <li>Connect the app to a <b>business portfolio</b>. Meta shows the Unified login setup only for apps owned by one.</li>
            <li>Open <span className="kbd">Use cases → Manage messaging &amp; content on Instagram → Customize → API setup with Unified login</span>.</li>
            <li>Choose <b>Create new configuration</b> and keep the system-user access token. Check that it includes the required permissions below, then choose <b>Use this configuration</b>. Leave the redirect URL for step 6.</li>
            <li>While the app is in Development mode, choose <b>Add account</b> under <b>Generate access tokens</b> and invite your Instagram professional (Business or Creator) account. Accept on instagram.com: Settings → Website permissions → Apps and websites → Tester invites.</li>
            <li>You don't need to generate or paste an access token. The studio gets its own when you connect in step 7.</li>
          </ol>
          <h3 style={{ margin: "12px 0 8px" }}>Permissions this studio needs in the configuration</h3>
          <div className="scopes">
            {c.scopes.map((p: any) => (
              <div className="scope" key={p.scope}>
                <Badge value={p.required ? "required" : "optional"} tone={p.required ? "info" : "muted"} />
                <span className="mono">{p.scope}</span>
                <span />
                <span className="small muted">{p.purpose}</span>
              </div>
            ))}
          </div>
          <p className="small muted">A permission is shown as granted only after Meta confirms it, either right after login or in a live API call (step 9).</p>
        </Step>

        <Step n={3} state={steps[2]} open={current === 2} title="Enter the App ID, App Secret and Configuration ID" sub={c.app_id ? `App ID ${c.app_id} · ${c.source === "database" ? "saved in the studio (encrypted)" : "from server environment"}` : "Stored encrypted in the database, never shown again"}>
          <CredentialsForm c={c} onSaved={reload} />
        </Step>

        <Step n={4} state={steps[3]} open={current === 3} title="Validate the credentials with Meta" sub={VALIDATION_LABEL[c.validation?.status ?? "never"]}>
          <ValidatePanel c={c} onDone={reload} />
        </Step>

        <Step n={5} state={steps[4]} open={current === 4} title="Your OAuth redirect URI" sub={c.redirect_uri}>
          <RedirectPanel c={c} onSaved={reload} />
        </Step>

        <Step n={6} state={steps[5]} open={current === 5} title="Register the redirect URI in the Meta developer console" sub="Must match exactly, character for character">
          <ol>
            <li>Open <span className="kbd">Use cases → Manage messaging &amp; content on Instagram → Customize → API setup with Unified login</span> and find <b>Redirect URL</b> under your configuration.</li>
            <li>Paste this URI, then choose <b>Save</b>:</li>
          </ol>
          <CopyField value={c.redirect_uri} />
          <p className="small muted">Meta's dashboard sometimes adds a trailing slash. Check that the saved entry matches the line above exactly.</p>
          <label className="check" style={{ marginTop: 8 }}>
            <input type="checkbox" checked={registered} onChange={(e) => { setRegistered(e.target.checked); try { localStorage.setItem("tm_ig_uri_registered", e.target.checked ? "1" : "0"); } catch {} }} />
            I've saved it in the Meta dashboard
          </label>
        </Step>

        <Step n={7} state={steps[6]} open={current === 6} title="Connect an Instagram account" sub={active.length ? `${active.length} connected` : "You'll sign in on Meta's site. This studio never sees your password."}>
          <p className="small muted" style={{ marginTop: 0 }}>You'll be sent to Meta to sign in, choose your business portfolio and select the Instagram accounts to share, then brought back here. Every account you select is connected. The studio stores only an encrypted access token.</p>
          <ConnectButton disabled={!s || ["not_configured", "configuration_incomplete", "validation_failed"].includes(s.status)} label={active.length ? "Connect another account" : "Connect Instagram account"} />
        </Step>

        <Step n={8} state={steps[7]} open={current === 7} title="Connected accounts and permissions" sub={active.length ? active.map((a) => `@${a.username}`).join(", ") : "None yet"}>
          <Accounts accounts={accounts} onChange={reload} onTest={(r) => setTest(r)} />
        </Step>

        <Step n={9} state={steps[8]} open={current === 8 || !!test} title="Test the integration" sub={lastTest?.ran_at ? `Last run ${fmtDate(lastTest.ran_at)} · ${lastTest.ok ? "all required checks passed" : "needs attention"}` : "Checks credentials, token, permissions and media access with Meta"}>
          <TestPanel result={lastTest} canRun={active.length > 0} onRun={async () => { setTest(await api(`${BASE}/test`, { method: "POST", json: {} })); reload(); }} />
        </Step>
      </div>
    </>
  );
}

function Head() {
  return (
    <div className="page-head">
      <div>
        <div className="crumbs"><Link href="/settings">Settings</Link> / Integrations / Instagram</div>
        <h1>INSTAGRAM INTEGRATION</h1>
        <p className="muted">Instagram API with Unified Login. Configure it here; no server files to edit.</p>
      </div>
    </div>
  );
}

function Step({ n, state, open, title, sub, children }: { n: number; state: StepState; open: boolean; title: string; sub?: string; children: ReactNode }) {
  const ref = useRef<HTMLDetailsElement>(null);
  useEffect(() => { if (open && ref.current) ref.current.open = true; }, [open]);
  return (
    <details ref={ref} className={`step ${state}`} data-step={n} data-state={state}>
      <summary>
        <span className="num">{state === "done" ? "✓" : state === "failed" ? "!" : n}</span>
        <span style={{ minWidth: 0 }}>
          <div className="step-t">{title}</div>
          {sub && <div className="step-s" style={{ overflowWrap: "anywhere" }}>{sub}</div>}
        </span>
        <span className="chev">›</span>
      </summary>
      <div className="step-b">{children}</div>
    </details>
  );
}

function CredentialsForm({ c, onSaved }: { c: any; onSaved: () => void }) {
  const [appId, setAppId] = useState(c.source === "database" ? c.app_id : "");
  const [secret, setSecret] = useState("");
  const [configId, setConfigId] = useState(c.config_id || "");
  const [show, setShow] = useState(false);
  const [version, setVersion] = useState(c.api_version);
  const [saved, setSaved] = useState("");
  const idErr = appId && !/^\d{6,20}$/.test(appId.trim()) ? "Digits only: the App ID is a 6–20 digit number." : "";
  const sv = secret.trim();
  const secretErr = !sv ? "" : /^(EAA|IGAA|IGQ|IGAB)/.test(sv) || sv.length > 64
    ? "That's an access token, not the App Secret. Use the 32-character App secret from App settings → Basic (Show → copy)."
    : !/^[0-9a-fA-F]{32}$/.test(sv) ? `The App Secret is exactly 32 characters (0–9, a–f). This is ${sv.length}.` : "";
  const verErr = version && !/^v\d{2,3}\.0$/.test(version.trim()) ? "Format: v26.0" : "";
  const cid = configId.trim();
  const cfgErr = !cid || /^\d{6,24}$/.test(cid) || /[?&]config_id=\d{6,24}(&|$)/.test(cid) ? "" : "Paste the number, or the whole Login URL that contains config_id=.";
  const needSecret = !(c.source === "database" && c.app_secret_configured);
  const usingEnv = !appId.trim() && !sv && c.source === "environment"; // only the configuration ID is being saved
  const canSave = cid && !cfgErr && !idErr && !secretErr && !verErr && (usingEnv || (appId.trim() && (sv || !needSecret)));
  return (
    <div className="col">
      {c.source === "environment" && (
        <div className="alert info small" style={{ margin: 0 }}>
          The server's environment currently supplies the credentials (App ID <span className="mono">{c.env_app_id || c.app_id || "—"}</span>). Saving here overrides them for every studio process within a few seconds, with no redeploy. The server's <span className="mono">.env</span> isn't changed, and you can switch back at any time.
        </div>
      )}
      {c.secret_error && <div className="alert bad small" style={{ margin: 0 }}>{c.secret_error}</div>}
      <div className="form f2">
        <label>App ID
          <input inputMode="numeric" autoComplete="off" value={appId} placeholder={c.app_id || "e.g. 990602627938098"} onChange={(e) => setAppId(e.target.value.replace(/\s/g, ""))} />
          {idErr ? <span className="field-err">{idErr}</span> : <span className="field-hint">From App settings → Basic. Not secret.</span>}
        </label>
        <label>App Secret
          <span className="secret">
            <input type={show ? "text" : "password"} autoComplete="new-password" spellCheck={false} value={secret}
              placeholder={c.app_secret_configured ? `${c.app_secret_masked || "••••••••"} (saved, leave blank to keep)` : "Paste the app secret"}
              onChange={(e) => setSecret(e.target.value)} />
            <button type="button" onClick={() => setShow(!show)} aria-label={show ? "Hide secret" : "Show secret"}>{show ? "Hide" : "Show"}</button>
          </span>
          {secretErr ? <span className="field-err">{secretErr}</span> : <span className="field-hint">Encrypted with the server key before it's stored. It's never sent back to the browser.</span>}
        </label>
        <label>Configuration ID
          <input autoComplete="off" spellCheck={false} value={configId} placeholder="Paste the ID or the whole Login URL" onChange={(e) => setConfigId(e.target.value)} />
          {cfgErr ? <span className="field-err">{cfgErr}</span> : <span className="field-hint">The config_id in the Login URL, from API setup with Unified login. Not secret.</span>}
        </label>
      </div>
      <details>
        <summary className="small muted" style={{ cursor: "pointer" }}>Advanced: Instagram API version</summary>
        <div className="form f2" style={{ marginTop: 8 }}>
          <label>API version
            <input value={version} onChange={(e) => setVersion(e.target.value.trim())} />
            {verErr ? <span className="field-err">{verErr}</span> : <span className="field-hint">Currently {c.api_version} ({c.api_version_source}). Change only when moving to a newer Graph API version.</span>}
          </label>
        </div>
      </details>
      <div className="row gap">
        <ActionButton kind="primary" disabled={!canSave} onClick={async () => {
          await api(`${BASE}/config`, { method: "PUT", json: { app_id: usingEnv ? null : appId.trim(), app_secret: sv || null, config_id: cid, api_version: version.trim() !== c.api_version ? version.trim() : null } });
          setSecret(""); setShow(false); setSaved("Saved. Next: validate with Meta."); onSaved();
        }}>Save credentials</ActionButton>
        {c.db_credentials_present && c.env_credentials_present && (
          <ActionButton kind="ghost" confirm="Stop using the credentials saved here and go back to INSTAGRAM_APP_ID / INSTAGRAM_APP_SECRET from the server environment?"
            onClick={async () => { await api(`${BASE}/config`, { method: "PUT", json: { clear_credentials: true } }); setAppId(""); setConfigId(""); onSaved(); }}>
            Use server environment instead
          </ActionButton>
        )}
        {saved && <span className="small" style={{ color: "var(--good)" }}>{saved}</span>}
      </div>
    </div>
  );
}

function ValidatePanel({ c, onDone }: { c: any; onDone: () => void }) {
  const [res, setRes] = useState<any>(null);
  const v = c.validation ?? {};
  const tone = v.status === "verified" || v.status === "app_recognised" ? "good" : v.status === "rejected" ? "bad" : v.status === "error" ? "warn" : "info";
  return (
    <div className="col">
      <p className="small muted" style={{ margin: 0 }}>
        The server asks Meta to confirm this App ID and App Secret. The Configuration ID is checked when you connect an account in step 7.
      </p>
      {v.status && v.status !== "never" && (
        <div className={`alert ${tone} small`} style={{ margin: 0 }}>
          <b>{VALIDATION_LABEL[v.status]}</b>{v.validated_at && <span className="muted"> · {fmtDate(v.validated_at)}</span>}
          {v.message && <div>{v.message}</div>}
          {v.secret_verified_at && <div className="muted">App Secret confirmed on {fmtDate(v.secret_verified_at)}.</div>}
        </div>
      )}
      {res?.result?.status === "error" && v.status !== "error" && <div className="alert warn small" style={{ margin: 0 }}>{res.result.message}</div>}
      <div><ActionButton kind="primary" disabled={!c.app_id || !c.app_secret_configured} onClick={async () => { setRes(await api(`${BASE}/validate`, { method: "POST" })); onDone(); }}>
        Validate with Meta
      </ActionButton></div>
    </div>
  );
}

function RedirectPanel({ c, onSaved }: { c: any; onSaved: () => void }) {
  const [domain, setDomain] = useState(c.public_base_url.replace(/^https?:\/\//, ""));
  const [preview, setPreview] = useState<{ uri?: string; err?: string }>({ uri: c.redirect_uri });
  const changed = preview.uri && preview.uri !== c.redirect_uri;
  useEffect(() => {
    const t = setTimeout(async () => {
      if (!domain.trim()) return setPreview({ err: "Enter a domain" });
      try {
        const r = await api(`${BASE}/redirect-uri?domain=${encodeURIComponent(domain.trim())}`);
        setPreview({ uri: r.redirect_uri });
      } catch (e: any) { setPreview({ err: e.message }); }
    }, 350);
    return () => clearTimeout(t);
  }, [domain]);
  return (
    <div className="col">
      <p className="small muted" style={{ margin: 0 }}>Generated from the studio's public domain. Meta sends you back to this address after you approve access.</p>
      <CopyField value={c.redirect_uri} />
      <details>
        <summary className="small muted" style={{ cursor: "pointer" }}>Change domain (source: {c.public_base_url_source})</summary>
        <div className="col" style={{ marginTop: 8 }}>
          <label>Public domain
            <input value={domain} onChange={(e) => setDomain(e.target.value)} placeholder="srv2290730.hstgr.cloud" autoCapitalize="none" autoCorrect="off" />
            {preview.err ? <span className="field-err">{preview.err}</span> : <span className="field-hint">New redirect URI: <span className="mono" style={{ color: "var(--teal)" }}>{preview.uri}</span></span>}
          </label>
          <p className="small muted" style={{ margin: 0 }}>The domain must already point at this server and serve the studio over HTTPS. After changing it, register the new URI in Meta (step 6) and reconnect accounts.</p>
          <div className="row gap">
            <ActionButton kind="primary" disabled={!changed || !!preview.err} onClick={async () => { await api(`${BASE}/config`, { method: "PUT", json: { public_base_url: domain.trim() } }); onSaved(); }}>Save domain</ActionButton>
            {c.public_base_url_source === "database" && (
              <ActionButton kind="ghost" onClick={async () => { await api(`${BASE}/config`, { method: "PUT", json: { public_base_url: "" } }); onSaved(); }}>Reset to server default</ActionButton>
            )}
          </div>
        </div>
      </details>
    </div>
  );
}

function CopyField({ value }: { value: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try { await navigator.clipboard.writeText(value); }
    catch {
      const t = document.createElement("textarea");
      t.value = value; document.body.appendChild(t); t.select(); document.execCommand("copy"); t.remove();
    }
    setCopied(true); setTimeout(() => setCopied(false), 1800);
  };
  return (
    <div className="uri">
      <code data-testid="redirect-uri">{value}</code>
      <button className={`btn ${copied ? "good" : ""}`} onClick={copy} style={{ minWidth: 86 }}>{copied ? "Copied ✓" : "Copy"}</button>
    </div>
  );
}

function ConnectButton({ disabled, label, accountId, kind = "primary" }: { disabled?: boolean; label: string; accountId?: number; kind?: string }) {
  return (
    <ActionButton kind={kind} disabled={disabled} onClick={async () => {
      const r = await api(`/api/instagram/connect${accountId ? `?account_id=${accountId}` : ""}`);
      window.location.href = r.url;
    }}>{label}</ActionButton>
  );
}

function Accounts({ accounts, onChange, onTest }: { accounts: any[]; onChange: () => void; onTest: (r: any) => void }) {
  const [confirming, setConfirming] = useState<number | null>(null);
  const active = accounts.filter((a) => a.active);
  const old = accounts.filter((a) => !a.active);
  if (!active.length && !old.length) return <div className="empty">No accounts yet. Connect one in step 7.</div>;
  return (
    <div className="accts">
      {active.map((a) => (
        <div key={a.id} className={`acct ${a.is_default ? "default" : ""}`} data-testid={`acct-${a.username}`}>
          <div className="acct-top">
            {a.profile_picture_url ? <img className="avatar" src={a.profile_picture_url} alt="" referrerPolicy="no-referrer" onError={(e) => ((e.target as HTMLImageElement).style.display = "none")} />
              : <span className="avatar">{(a.username || "?")[0].toUpperCase()}</span>}
            <div style={{ minWidth: 0 }}>
              <div className="acct-name">@{a.username} {a.is_default && <Badge value="default" tone="warn" />}</div>
              <div className="small muted">{a.name || a.account_type} · <span className="mono">ID {a.ig_user_id}</span></div>
            </div>
            <span className="right"><Badge value={a.status.replace(/_/g, " ")} tone={ACCT_TONE[a.status]} /></span>
          </div>
          {a.last_error && <div className="alert bad small" style={{ margin: 0 }}>{a.last_error}</div>}
          {a.app_mismatch && <div className="alert warn small" style={{ margin: 0 }}>Connected through a different Meta app than the one configured now. Reauthorize to move it to the current app.</div>}
          <div className="acct-facts">
            <div><span>Token expires</span>{a.token_expires_at ? `${fmtDate(a.token_expires_at, false)} (${a.token_days_left}d)` : a.status === "connected" ? "Never" : "—"}</div>
            <div><span>Last sync</span>{fmtDate(a.last_sync_at)}</div>
            <div><span>Followers</span>{fmtNum(a.followers_count)}</div>
            <div><span>Last published</span>{a.last_published ? (a.last_published.permalink ? <a href={a.last_published.permalink} target="_blank" rel="noreferrer">{fmtDate(a.last_published.published_at, false)}</a> : fmtDate(a.last_published.published_at, false)) : "—"}</div>
          </div>
          <div className="perm-chips">
            {a.permissions.map((p: any) => (
              <span key={p.scope} title={p.detail || ""}><Badge value={`${p.scope.replace("instagram_", "")}: ${PERM_LABEL[p.status]}`} tone={PERM_TONE[p.status]} /></span>
            ))}
          </div>
          {confirming === a.id ? (
            <div className="confirm">
              <span>Disconnect <b>@{a.username}</b>? Its stored token is deleted and its scheduled posts are cancelled.</span>
              <span className="row gap right">
                <button className="btn sm ghost" onClick={() => setConfirming(null)}>Keep</button>
                <ActionButton kind="sm danger" onClick={async () => { await api(`${BASE}/disconnect`, { method: "POST", json: { account_id: a.id } }); setConfirming(null); onChange(); }}>Yes, disconnect</ActionButton>
              </span>
            </div>
          ) : (
            <div className="row gap">
              {!a.is_default && <ActionButton kind="sm" onClick={async () => { await api(`${BASE}/default`, { method: "POST", json: { account_id: a.id } }); onChange(); }}>Make default</ActionButton>}
              <ActionButton kind="sm" onClick={async () => { onTest(await api(`${BASE}/test`, { method: "POST", json: { account_id: a.id } })); onChange(); }}>Test</ActionButton>
              <ConnectButton kind="sm ghost" label="Reauthorize" accountId={a.id} />
              <button className="btn sm danger" onClick={() => setConfirming(a.id)}>Disconnect</button>
            </div>
          )}
        </div>
      ))}
      {old.length > 0 && (
        <details>
          <summary className="small muted" style={{ cursor: "pointer" }}>{old.length} disconnected account(s)</summary>
          {old.map((a) => (
            <div key={a.id} className="row gap small" style={{ marginTop: 8 }}>
              <span>@{a.username}</span><Badge value="disconnected" tone="muted" />
              <ConnectButton kind="sm ghost" label="Reconnect" accountId={a.id} />
            </div>
          ))}
        </details>
      )}
    </div>
  );
}

function TestPanel({ result, canRun, onRun }: { result: any; canRun: boolean; onRun: () => Promise<void> }) {
  const icon: Record<string, string> = { pass: "✓", fail: "✕", warn: "!", skip: "–" };
  return (
    <div className="col">
      {!canRun && <div className="empty">Connect an account first (step 7).</div>}
      {result?.checks && (
        <>
          <div className={`alert ${result.ok ? "good" : "bad"} small`} style={{ margin: 0 }} data-testid="test-summary">
            <b>{result.ok ? "All required checks passed." : "Some checks failed. Publishing may not work until they're fixed."}</b>
            <span className="muted"> · {fmtDate(result.ran_at)}</span>
          </div>
          <div className="checks">
            {result.checks.map((ch: any) => (
              <div key={ch.id} className={`chk ${ch.status}`}>
                <span className="ic">{icon[ch.status]}</span>
                <div><b>{ch.label}</b><p>{ch.detail}</p></div>
              </div>
            ))}
          </div>
          {result.note && <p className="small muted" style={{ margin: 0 }}>{result.note}</p>}
        </>
      )}
      {canRun && <div><ActionButton kind="primary" onClick={onRun}>{result?.checks ? "Run again" : "Run test"}</ActionButton></div>}
    </div>
  );
}
