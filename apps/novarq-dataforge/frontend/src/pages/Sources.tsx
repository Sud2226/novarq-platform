import { Link } from "react-router-dom";
import { Page } from "../components/ui";

const GROUPS: { title: string; items: { name: string; status: "live" | "planned"; note: string }[] }[] = [
  { title: "Files", items: [
    { name: "Excel (.xlsx .xlsm .xls .xlsb .ods)", status: "live", note: "All worksheets, header-row detection" },
    { name: "CSV / TSV / TXT", status: "live", note: "Streaming ingest, delimiter + encoding detection" },
    { name: "JSON / NDJSON", status: "live", note: "Nested objects flattened" },
    { name: "XML", status: "live", note: "Repeating record element detected" },
    { name: "ZIP bundles", status: "live", note: "Members extracted with zip-bomb/zip-slip guards" },
    { name: "PDF tables", status: "planned", note: "Phase 6" },
    { name: "Google Sheets", status: "planned", note: "Phase 6 (OAuth)" },
  ]},
  { title: "Email", items: [
    { name: "Gmail", status: "planned", note: "Phase 6: OAuth, sender/subject/date filters, attachment pickup" },
    { name: "Microsoft Outlook / 365", status: "planned", note: "Phase 6: Microsoft Graph" },
  ]},
  { title: "Databases", items: ["PostgreSQL", "MySQL", "Microsoft SQL Server", "Oracle Database", "MongoDB"].map((n) => ({ name: n, status: "planned" as const, note: "Phase 6: connection wizard, test, table discovery, query pushdown" })) },
  { title: "Enterprise & transport", items: ["SAP", "Salesforce", "LOS / LMS", "ERP / CRM", "REST API", "Webhooks", "SFTP", "S3 / Azure Blob / GCS"].map((n) => ({ name: n, status: "planned" as const, note: "Phase 6" })) },
];

export default function Sources() {
  return (
    <Page title="Data Sources" subtitle="What can feed DataForge today, and what is scheduled. Connectors that need credentials get a configuration + test-connection wizard in Phase 6.">
      <div className="space-y-5">
        {GROUPS.map((g) => (
          <div key={g.title}>
            <div className="label mb-2">{g.title}</div>
            <div className="grid sm:grid-cols-2 xl:grid-cols-4 gap-3">
              {g.items.map((i) => (
                <div key={i.name} className={`card p-3 ${i.status === "planned" ? "opacity-70" : ""}`}>
                  <div className="flex items-center"><div className="font-medium">{i.name}</div>
                    <span className={`badge ml-auto ${i.status === "live" ? "bg-emerald-50 text-emerald-700" : "bg-slate-100 text-slate-500"}`}>{i.status === "live" ? "Available" : "Planned"}</span></div>
                  <div className="text-xs text-slate-500 mt-1">{i.note}</div>
                  {i.status === "live" && <Link to="/upload" className="text-xs text-accent mt-2 inline-block">Upload →</Link>}
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>
    </Page>
  );
}
