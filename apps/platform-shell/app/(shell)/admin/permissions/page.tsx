import { PageHeader } from "@/components/ui";

const ROWS = [
  ["Read-only", "Viewer (once added)", "Viewer", "Viewer", "Viewer", "Studio, view only"],
  ["Standard", "Sales Rep", "Editor", "Editor", "Operations Executive", "Full studio"],
  ["Manager", "Sales Manager", "Editor", "Editor", "Department Manager", "Full studio"],
  ["App admin", "Admin", "Admin", "Admin", "Organisation Admin", "Full studio"],
];

export default function PermissionsPage() {
  return (
    <>
      <PageHeader title="Permissions" lead="How each access level maps to the application's own roles. Each application still checks its own permissions on every action." />
      <div className="panel overflow-x-auto">
        <table className="w-full min-w-[760px]">
          <thead className="border-b border-line">
            <tr>
              <th className="th">Access level</th><th className="th">LeadPilot AI</th><th className="th">Insight</th>
              <th className="th">DataForge</th><th className="th">AI Workforce</th><th className="th">Time Machine</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {ROWS.map(([level, ...apps]) => (
              <tr key={level}>
                <td className="td font-medium text-ink">{level}</td>
                {apps.map((a, i) => <td key={i} className="td text-slate">{a}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-6 max-w-3xl text-sm text-muted">
        Read-only access is also enforced before a request reaches the application: anything other than viewing is refused.
        Workforce&apos;s specialist roles (Automation Developer, Approver, Auditor) are given inside AI Workforce by its admins.
      </p>
    </>
  );
}
