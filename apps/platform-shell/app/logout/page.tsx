"use client";
import { useEffect } from "react";
import { useSession } from "@/lib/session";

export default function LogoutPage() {
  const { logout } = useSession();
  useEffect(() => {
    logout().finally(() => window.location.replace("/login"));
  }, [logout]);
  return <div className="flex h-screen items-center justify-center text-sm text-muted">Signing out…</div>;
}
