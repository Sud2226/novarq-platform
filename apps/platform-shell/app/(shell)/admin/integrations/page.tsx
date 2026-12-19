import { AppMark, PageHeader } from "@/components/ui";

const PLACES = [
  { slug: "leadpilot", name: "LeadPilot AI", where: "Team members and invitations. The copilot's AI key is a server setting.", path: "/leadpilot/settings" },
  { slug: "insight", name: "NOVARQ Insight", where: "Organisation settings. Data connectors are on Insight's roadmap.", path: "/insight/settings" },
  { slug: "dataforge", name: "NOVARQ DataForge", where: "Templates and outputs. Connections are on DataForge's roadmap.", path: "/dataforge/" },
  { slug: "workforce", name: "NOVARQ AI Workforce", where: "Mailboxes, SMTP, REST APIs, web portals, API keys", path: "/workforce/integrations" },
  { slug: "timemachine", name: "Time Machine India", where: "Instagram (Meta app), AI providers", path: "/timemachine/settings" },
];

export default function IntegrationsPage() {
  return (
    <>
      <PageHeader title="Integrations" lead="Each application keeps its own integration credentials, encrypted, inside the application. The platform never stores or shows them." />
      <ul className="panel divide-y divide-line">
        {PLACES.map((p) => (
          <li key={p.slug} className="flex flex-wrap items-center gap-4 px-5 py-4">
            <AppMark slug={p.slug} size={32} />
            <div className="min-w-0 flex-1">
              <p className="font-medium text-ink">{p.name}</p>
              <p className="text-sm text-muted">{p.where}</p>
            </div>
            <a href={p.path} className="btn-quiet">Open settings</a>
          </li>
        ))}
      </ul>
    </>
  );
}
