import { NavLink, Route, Routes, Navigate } from "react-router-dom";
import {
  LayoutDashboard, Database, Upload, Table2, GitMerge, LayoutTemplate, Sigma, ShieldCheck, Scale, FileWarning,
  Cpu, FolderDown, Plug, Users, ScrollText,
} from "lucide-react";
import Dashboard from "./pages/Dashboard";
import UploadPage from "./pages/Upload";
import Explorer from "./pages/Explorer";
import Builder from "./pages/Builder";
import Templates from "./pages/Templates";
import Jobs from "./pages/Jobs";
import Outputs from "./pages/Outputs";
import Audit from "./pages/Audit";
import Sources from "./pages/Sources";
import Planned from "./pages/Planned";

const NAV = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/sources", label: "Data Sources", icon: Database },
  { to: "/upload", label: "File Upload", icon: Upload },
  { to: "/explorer", label: "Data Explorer", icon: Table2 },
  { to: "/mapping", label: "Data Mapping", icon: GitMerge },
  { to: "/templates", label: "Master Templates", icon: LayoutTemplate },
  { to: "/formulas", label: "Formula Builder", icon: Sigma, phase: 3 },
  { to: "/validation", label: "Validation Rules", icon: ShieldCheck, phase: 4 },
  { to: "/reconciliation", label: "Reconciliation", icon: Scale, phase: 4 },
  { to: "/mismatch", label: "Mismatch Reports", icon: FileWarning, phase: 5 },
  { to: "/jobs", label: "Processing Jobs", icon: Cpu },
  { to: "/outputs", label: "Output Management", icon: FolderDown },
  { to: "/integrations", label: "Integration Settings", icon: Plug, phase: 6 },
  { to: "/users", label: "User Management", icon: Users, phase: 7 },
  { to: "/audit", label: "Audit Logs", icon: ScrollText },
];

export default function App() {
  return (
    <div className="flex h-full">
      <aside className="w-60 shrink-0 bg-ink text-slate-300 flex flex-col">
        <div className="px-5 py-5 border-b border-white/10">
          <div className="flex items-center gap-2">
            <svg width="28" height="28" viewBox="0 0 32 32"><rect width="32" height="32" rx="7" fill="#16365e" /><path d="M8 23V9l16 14V9" stroke="#38bdf8" strokeWidth="3.2" fill="none" strokeLinecap="round" strokeLinejoin="round" /></svg>
            <div>
              <div className="text-white font-semibold tracking-wide leading-tight">NOVARQ</div>
              <div className="text-[11px] text-sky-300/80 leading-tight">DataForge</div>
            </div>
          </div>
          <div className="text-[10.5px] text-slate-400 mt-2">Connect. Transform. Validate. Reconcile.</div>
        </div>
        <nav className="flex-1 overflow-y-auto py-3">
          {NAV.map(({ to, label, icon: Icon, phase }) => (
            <NavLink key={to} to={to}
              className={({ isActive }) => `flex items-center gap-2.5 mx-2 px-3 py-2 rounded-lg text-[13px] ${isActive ? "bg-white/10 text-white" : "hover:bg-white/5"}`}>
              <Icon size={16} className="shrink-0" />
              <span className="flex-1">{label}</span>
              {phase && <span className="text-[10px] rounded bg-white/10 px-1.5 py-0.5 text-slate-400" title={`Planned for phase ${phase}`}>P{phase}</span>}
            </NavLink>
          ))}
        </nav>
        <div className="px-5 py-3 text-[11px] text-slate-500 border-t border-white/10">v0.1 · Phase 1 build</div>
      </aside>
      <main className="flex-1 overflow-auto">
        <Routes>
          <Route path="/" element={<Navigate to="/dashboard" replace />} />
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/sources" element={<Sources />} />
          <Route path="/upload" element={<UploadPage />} />
          <Route path="/explorer" element={<Explorer />} />
          <Route path="/explorer/:sheetId" element={<Explorer />} />
          <Route path="/mapping" element={<Builder />} />
          <Route path="/mapping/:templateId" element={<Builder />} />
          <Route path="/templates" element={<Templates />} />
          <Route path="/jobs" element={<Jobs />} />
          <Route path="/jobs/:jobId" element={<Jobs />} />
          <Route path="/outputs" element={<Outputs />} />
          <Route path="/audit" element={<Audit />} />
          {NAV.filter((n) => n.phase).map((n) => (
            <Route key={n.to} path={n.to} element={<Planned title={n.label} phase={n.phase!} />} />
          ))}
        </Routes>
      </main>
    </div>
  );
}
