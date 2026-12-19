import { PageHeader } from "@/components/ui";
import { ROLES } from "@/lib/apps";

export default function RolesPage() {
  return (
    <>
      <PageHeader title="Roles" lead="A platform role sets what someone can do on the platform itself. Access to each application is set separately, per user." />
      <div className="panel overflow-x-auto">
        <table className="w-full min-w-[600px]">
          <thead className="border-b border-line"><tr><th className="th">Platform role</th><th className="th">What it allows</th></tr></thead>
          <tbody className="divide-y divide-line">
            {ROLES.map((r) => (
              <tr key={r.value}><td className="td font-medium text-ink">{r.label}</td><td className="td text-slate">{r.hint}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
      <ul className="mt-6 max-w-3xl list-disc space-y-1.5 pl-5 text-sm text-slate">
        <li>Only Super and Platform Administrators see Administration.</li>
        <li>Only a Super Administrator can create, change or reset another Super Administrator.</li>
        <li>The last active Super Administrator can&apos;t be demoted or disabled.</li>
      </ul>
    </>
  );
}
