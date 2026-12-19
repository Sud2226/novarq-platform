export function Logo({ dark = false, size = "md" }: { dark?: boolean; size?: "md" | "lg" }) {
  const s = size === "lg" ? "h-10 w-10" : "h-8 w-8";
  return (
    <div className="flex items-center gap-2.5">
      <div className={`${s} relative flex items-center justify-center rounded-xl bg-gradient-to-br from-electric-400 to-electric-700 shadow-lg shadow-electric-500/30`}>
        <svg viewBox="0 0 24 24" className="h-1/2 w-1/2 text-white" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round">
          <path d="M5 19V5l14 14V5" />
        </svg>
      </div>
      <div className="leading-tight">
        <p className={`font-semibold tracking-wide ${dark ? "text-white" : "text-navy-900"} ${size === "lg" ? "text-lg" : "text-sm"}`}>NOVARQ</p>
        <p className={`text-[10px] font-medium uppercase tracking-[0.18em] ${dark ? "text-electric-400" : "text-electric-600"}`}>AI Workforce</p>
      </div>
    </div>
  );
}
