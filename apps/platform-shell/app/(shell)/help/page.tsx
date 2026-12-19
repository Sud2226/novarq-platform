import { PageHeader } from "@/components/ui";

const TOPICS = [
  {
    q: "How do I open an application?",
    a: "Select Open next to it on Home or Applications, or pick it under Switch to in the sidebar. You stay signed in as you move between applications.",
  },
  {
    q: "An application says I don't have access",
    a: "Access to each application is granted separately. Ask an administrator to give you access, and to which level: Read-only, Standard, Manager or App admin.",
  },
  {
    q: "I can see an application but can't change anything",
    a: "You have Read-only access to it. Ask an administrator if you need to make changes.",
  },
  {
    q: "I forgot my password",
    a: "Ask an administrator to reset it. You'll get a one-time password and choose your own when you next sign in.",
  },
  {
    q: "I was signed out",
    a: "Sessions end after 8 hours without activity, and after 7 days in any case. Signing out on one page signs you out of every application.",
  },
  {
    q: "An application is marked Under maintenance",
    a: "Its administrators are working on it. Notifications usually say when it will be back.",
  },
];

export default function HelpPage() {
  return (
    <>
      <PageHeader title="Help centre" lead="Answers to the common questions about signing in and opening applications." />
      <dl className="max-w-3xl divide-y divide-line border-y border-line">
        {TOPICS.map((t) => (
          <div key={t.q} className="py-5">
            <dt className="font-semibold text-ink">{t.q}</dt>
            <dd className="mt-1.5 text-[15px] leading-relaxed text-slate">{t.a}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-6 text-sm text-muted">Each application also has its own guide, inside the application.</p>
    </>
  );
}
