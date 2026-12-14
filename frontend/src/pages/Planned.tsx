import { Page } from "../components/ui";

const SCOPE: Record<number, string> = {
  3: "Visual formula builder (SUMIFS, XLOOKUP, IF/IFS, DATEDIF, TEXT …) compiled to safe Polars expressions — no eval of user input. Syntax validation, preview and reusable formula templates.",
  4: "Structural, data-level, business-rule and cross-file validation against the master structure; reconciliation by configurable keys with exact, case-insensitive, normalized and tolerance-based comparison.",
  5: "Exception store with assign/resolve workflow and the 11 downloadable report types, one worksheet per category.",
  6: "Connection wizard with credential vault and test-connection for databases, Gmail/Outlook, SFTP, REST, SAP and cloud storage; scheduler; 10M+ row benchmark.",
  7: "Login (OIDC/JWT), role-based access, tenant isolation, encryption at rest, retention and secure deletion, approval workflows.",
};

export default function Planned({ title, phase }: { title: string; phase: number }) {
  return (
    <Page title={title} subtitle={`Scheduled for Phase ${phase}`}>
      <div className="card p-6 max-w-3xl">
        <div className="badge bg-slate-100 text-slate-600 mb-3">Not built yet</div>
        <p className="text-sm text-slate-700 leading-relaxed">{SCOPE[phase]}</p>
        <p className="text-xs text-slate-500 mt-4">The database tables for this module already exist (see docs/ARCHITECTURE.md), so it plugs in without migrations to existing data.</p>
      </div>
    </Page>
  );
}
