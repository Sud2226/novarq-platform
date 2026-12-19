export function AuthCard({ title, children, footer }: { title: string; children: React.ReactNode; footer?: React.ReactNode }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-brand-50 to-slate-50 p-4">
      <div className="w-full max-w-sm">
        <div className="mb-6 text-center">
          <div className="mx-auto mb-3 flex h-11 w-11 items-center justify-center rounded-xl bg-brand-600 font-bold text-white">LP</div>
          <h1 className="text-xl font-semibold">{title}</h1>
          <p className="mt-1 text-sm text-slate-500">Your AI-powered sales operations assistant</p>
        </div>
        <div className="card p-6">{children}</div>
        {footer && <div className="mt-4 text-center text-sm text-slate-600">{footer}</div>}
        <ul className="mt-6 space-y-2 text-sm text-slate-600">
          <li className="flex gap-2"><span className="text-brand-600">✓</span>Keep every lead, call and follow-up in one place</li>
          <li className="flex gap-2"><span className="text-brand-600">✓</span>Get reminders so no customer is forgotten</li>
          <li className="flex gap-2"><span className="text-brand-600">✦</span>Ask the AI who to call next. It never changes data without your OK</li>
        </ul>
      </div>
    </div>
  );
}
