"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";

// Set only on the NOVARQ platform, where the studio sits beside other applications.
const ON_PLATFORM = Boolean(process.env.NEXT_PUBLIC_PLATFORM_LOGIN);

const LINKS: [string, string, string][] = [
  ["/", "Dashboard", "◉"],
  ["/research", "Research & Timeline", "⌕"],
  ["/series", "Series & Episodes", "▤"],
  ["/approvals", "Approval Queue", "✓"],
  ["/calendar", "Publishing Calendar", "▦"],
  ["/instagram", "Instagram", "◎"],
  ["/analytics", "Analytics", "↗"],
  ["/settings", "Settings & Assets", "⚙"],
];

export default function Nav() {
  const path = usePathname();
  const [open, setOpen] = useState(false);
  return (
    <aside className={`nav ${open ? "open" : ""}`}>
      <div className="brand">
        <span className="clock" aria-hidden>◷</span>
        <div>
          <div className="brand-t">TIME MACHINE</div>
          <div className="brand-s">INDIA · REELS STUDIO</div>
        </div>
        <button className="nav-toggle" onClick={() => setOpen(!open)} aria-label="Menu">☰</button>
      </div>
      <nav onClick={() => setOpen(false)}>
        {LINKS.map(([href, label, icon]) => {
          const active = href === "/" ? path === "/" : path.startsWith(href);
          return (
            <Link key={href} href={href} className={active ? "active" : ""}>
              <span className="ico">{icon}</span>
              {label}
            </Link>
          );
        })}
        {ON_PLATFORM && (
          // A plain link, not <Link>: the platform launcher is another app, outside this studio's basePath.
          <a href="/">
            <span className="ico">←</span>
            All applications
          </a>
        )}
      </nav>
      <p className="tagline">“Some Memories Never Get Old. Let’s Go Back.”</p>
    </aside>
  );
}
