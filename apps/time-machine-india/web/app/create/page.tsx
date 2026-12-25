"use client";

import { useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { PageHead } from "@/components/ui";
import Create from "@/components/create";
import { FORMATS } from "@/components/studio";

function Inner() {
  const f = useSearchParams().get("format") ?? "reel";
  return <Create initial={FORMATS.some((x) => x[0] === f) ? f : "reel"} />;
}

export default function CreatePage() {
  return <><PageHead title="Create content" sub="Describe the idea, choose what to make, and set the details. You approve the brief before any picture or video is paid for." /><Suspense><Inner /></Suspense></>;
}
