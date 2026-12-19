import type { Metadata } from "next";
import "./globals.css";
import { SessionProvider } from "@/lib/session";

export const metadata: Metadata = {
  title: "NOVARQ",
  description: "One sign-in for LeadPilot AI, NOVARQ Insight, DataForge, AI Workforce and Time Machine India",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-IN">
      <body>
        <SessionProvider>{children}</SessionProvider>
      </body>
    </html>
  );
}
