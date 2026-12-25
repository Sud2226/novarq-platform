"use client";

import Link from "next/link";
import { useState } from "react";
import { useApi } from "@/lib/api";
import { ActionButton, Badge, Card, ErrorBox, PageHead } from "@/components/ui";
import { Plat, social } from "@/components/social";

const Copy = ({ value }: { value: string }) => <div className="uri"><code>{value}</code><ActionButton kind="sm" onClick={() => navigator.clipboard.writeText(value)}>Copy</ActionButton></div>;

export default function Connections() {
  const yt = useApi("/api/social/apps/youtube"), fb = useApi("/api/social/apps/facebook");
  const [id, setId] = useState("");
  const [secret, setSecret] = useState("");
  const [config, setConfig] = useState("");
  const y = yt.data, f = fb.data;
  return (
    <>
      <div className="crumbs"><Link href="/settings">Settings</Link> / YouTube and Facebook connection</div>
      <PageHead title="YouTube and Facebook connection" sub="A one-time setup. Afterwards anyone here can connect channels and Pages from Social media accounts." />
      <ErrorBox error={yt.error || fb.error} />
      {y && <Card title={<span className="row gap"><Plat name="youtube" />YouTube</span>} actions={<Badge value={y.missing ? "Setup needed" : "Ready"} tone={y.missing ? "warn" : "good"} />}>
        <ol className="plain">
          <li>Open <a href="https://console.cloud.google.com/projectcreate" target="_blank" rel="noreferrer">Google Cloud</a> and create a project, for example “Time Machine India”.</li>
          <li>Turn on <a href="https://console.cloud.google.com/apis/library/youtube.googleapis.com" target="_blank" rel="noreferrer">YouTube Data API v3</a> and <a href="https://console.cloud.google.com/apis/library/youtubeanalytics.googleapis.com" target="_blank" rel="noreferrer">YouTube Analytics API</a>.</li>
          <li>Open <a href="https://console.cloud.google.com/auth/overview" target="_blank" rel="noreferrer">Google Auth Platform</a>. Choose “External”, add your email, and under “Audience” press “Publish app”. If it stays in “Testing”, Google ends every connection after 7 days.</li>
          <li>Under “Clients”, create a client of type “Web application”. Add this exact address under “Authorised redirect URIs”: <Copy value={y.redirect_uri} /></li>
          <li>Paste the client ID and client secret here.</li>
        </ol>
        <div className="form f2" style={{ marginTop: 14 }}>
          <label>Client ID<input value={id} placeholder={y.client_id || "….apps.googleusercontent.com"} autoComplete="off" onChange={(e) => setId(e.target.value)} /></label>
          <label>Client secret<input type="password" value={secret} placeholder={y.has_secret ? "Saved. Leave empty to keep it" : "GOCSPX-…"} autoComplete="new-password" onChange={(e) => setSecret(e.target.value)} /></label>
        </div>
        <div style={{ marginTop: 12 }}><ActionButton kind="primary" disabled={!id.trim() && !secret.trim()} onClick={async () => { await social("apps/youtube", { client_id: id.trim() || null, client_secret: secret.trim() || null }, "PUT"); setId(""); setSecret(""); yt.reload(); }}>Save</ActionButton></div>
        <p className="small muted">The secret is stored encrypted and never shown again. When you connect, Google may warn that the app isn’t verified. For your own channels choose “Advanced” and continue; verification is needed before many other people use it. Google allows 100 uploads a day for the whole app.</p>
      </Card>}
      {f && <Card title={<span className="row gap"><Plat name="facebook" />Facebook Pages</span>} actions={<Badge value={f.missing ? "Setup needed" : "Ready"} tone={f.missing ? "warn" : "good"} />}>
        <p style={{ marginTop: 0 }}>Facebook uses the same Meta app as Instagram{f.client_id && <> (app ID <span className="mono">{f.client_id}</span>)</>}.{f.missing && <> <Link href="/settings/integrations/instagram">Set that up first</Link>.</>}</p>
        <ol className="plain">
          <li>Open your app on <a href="https://developers.facebook.com/apps" target="_blank" rel="noreferrer">Meta for Developers</a> and add the use case for managing a Page.</li>
          <li>In the Facebook Login settings, add this under “Valid OAuth redirect URIs”: <Copy value={f.redirect_uri} /></li>
          <li>Allow these permissions: <span className="kbd">pages_show_list</span> <span className="kbd">pages_read_engagement</span> <span className="kbd">pages_manage_posts</span> <span className="kbd">read_insights</span></li>
          <li>If your app uses Facebook Login for Business, create a configuration with those permissions and paste its ID or Login URL here. Otherwise leave this empty.</li>
        </ol>
        <div className="row gap" style={{ marginTop: 12 }}><input value={config} aria-label="Configuration ID" placeholder={f.config_id || "Configuration ID (optional)"} style={{ maxWidth: 340 }} onChange={(e) => setConfig(e.target.value)} /><ActionButton onClick={async () => { await social("apps/facebook", { config_id: config }, "PUT"); setConfig(""); fb.reload(); }}>{config ? "Save" : "Clear the saved ID"}</ActionButton></div>
        <p className="small muted">People with a role in your Meta app can connect their own Pages straight away. Meta’s App Review is needed before others can.</p>
      </Card>}
      <Card title={<span className="row gap"><Plat name="instagram" />Instagram</span>}><p style={{ margin: 0 }}><Link href="/settings/integrations/instagram">Instagram has its own setup page</Link>, which stays as it was.</p></Card>
    </>
  );
}
