"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { Icon } from "@/components/icons";

// Set only on the NOVARQ platform, where the studio sits beside other applications.
const ON_PLATFORM = Boolean(process.env.NEXT_PUBLIC_PLATFORM_LOGIN);

const LINKS: [string, string, string][] = [
  ["/", "Dashboard", "home"], ["/create", "Create Content", "create"], ["/reel-studio", "AI Reel Studio", "reel"], ["/image-studio", "AI Image Studio", "image"], ["/carousel-studio", "AI Carousel Studio", "carousel"],
  ["/story-builder", "AI Story Builder", "storyboard"], ["/trends", "AI Trend Intelligence", "trends"], ["/projects", "My Projects", "folder"], ["/brand", "Brand Kit", "brand"], ["/calendar", "Content Calendar", "calendar"],
  ["/published", "Published Content", "sent"], ["/analytics", "Analytics", "chart"], ["/settings", "Settings", "settings"],
];

const TREND_LINKS: [string, string][] = [
  ["/trends", "Viral Dashboard"], ["/trends/instagram", "Instagram Trends"], ["/trends/india", "India Trending"], ["/trends/nostalgia", "Nostalgia Trends"],
  ["/trends/competitors", "Competitor Intelligence"], ["/trends/opportunities", "AI Content Opportunities"], ["/trends/studio", "AI Content Studio"],
  ["/trends/analytics", "Trend Analytics"], ["/trends/settings", "Research Settings"],
];

// The original series workflow, unchanged.
const SERIES_LINKS: [string, string, string][] = [
  ["/overview", "Reels overview", "clock"], ["/research", "Research & timeline", "search"], ["/series", "Series & episodes", "list"], ["/approvals", "Approval queue", "check"], ["/instagram", "Instagram", "camera"],
];

export default function Nav() {
  const path = usePathname();
  const [open, setOpen] = useState(false);
  const item = ([href, label, icon]: [string, string, string]) => {
    const active = href === "/" ? path === "/" : path.startsWith(href);
    return (
      <div key={href}>
        <Link href={href} className={active ? "active" : ""} aria-current={path === href ? "page" : undefined}><Icon name={icon} />{label}</Link>
        {href === "/trends" && active && (
          <div className="subnav">
            {TREND_LINKS.map(([h, l]) => <Link key={h} href={h} className={path === h ? "active" : ""} aria-current={path === h ? "page" : undefined}>{l}</Link>)}
          </div>
        )}
      </div>
    );
  };
  return (
    <aside className={`nav ${open ? "open" : ""}`}>
      <div className="brand">
        <span className="mark"><Icon name="reel" /></span>
        <div>
          <div className="brand-t">AI Content Studio</div>
          <div className="brand-s">Time Machine India</div>
        </div>
        <button className="nav-toggle" onClick={() => setOpen(!open)} aria-label="Menu" aria-expanded={open}>☰</button>
      </div>
      <nav onClick={() => setOpen(false)}>
        {LINKS.map(item)}
        <div className="nav-group">Nostalgia series</div>
        {SERIES_LINKS.map(item)}
        {ON_PLATFORM && (
          // A plain link, not <Link>: the platform launcher is another app, outside this studio's basePath.
          <a href="/"><Icon name="back" />All applications</a>
        )}
      </nav>
    </aside>
  );
}
