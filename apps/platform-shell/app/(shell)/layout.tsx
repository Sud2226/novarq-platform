"use client";
import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";
import { Shell } from "@/components/Shell";
import { useSession } from "@/lib/session";

export default function ShellLayout({ children }: { children: React.ReactNode }) {
  const { session, loading } = useSession();
  const router = useRouter();
  const path = usePathname();

  useEffect(() => {
    if (loading) return;
    const here = path + window.location.search;
    if (!session) router.replace(`/login?next=${encodeURIComponent(here)}`);
    else if (session.must_change_password) router.replace(`/account/password?next=${encodeURIComponent(here)}`);
  }, [loading, session, path, router]);

  if (loading || !session || session.must_change_password) {
    return <div className="flex h-screen items-center justify-center text-sm text-muted">Loading…</div>;
  }
  return <Shell>{children}</Shell>;
}
