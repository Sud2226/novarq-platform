"use client";
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { Shell } from "@/components/Shell";
import { useAuth } from "@/lib/auth";
import { OnboardingProvider } from "@/lib/onboarding";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const { user, loading, workspace } = useAuth();
  const router = useRouter();
  useEffect(() => {
    if (!loading && !user) router.replace("/login");
  }, [loading, user, router]);
  if (loading || !user) return <div className="flex h-screen items-center justify-center text-sm text-slate-500">Loading…</div>;
  if (!workspace) return <div className="flex h-screen items-center justify-center text-sm text-slate-500">You are not a member of any workspace.</div>;
  return (
    <OnboardingProvider>
      <Shell>{children}</Shell>
    </OnboardingProvider>
  );
}
