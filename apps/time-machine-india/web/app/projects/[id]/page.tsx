"use client";

import { useParams, useRouter } from "next/navigation";
import { useEffect } from "react";
import { useApi } from "@/lib/api";
import { ErrorBox } from "@/components/ui";

export default function Open() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const { data, error } = useApi(`/api/studio/projects/${id}`);
  useEffect(() => { if (data) router.replace(`/projects/${id}/${data.step}`); }, [data, id, router]);
  return error ? <ErrorBox error={error} /> : <div className="skeleton" />;
}
