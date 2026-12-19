"use client";
import { AppRow } from "@/components/AppRow";
import { Empty, ErrorLine, Loading, PageHeader } from "@/components/ui";
import { useApi } from "@/lib/hooks";
import type { MyApp } from "@/lib/types";

export default function FavoritesPage() {
  const { data, error, loading, reload } = useApi<MyApp[]>("/auth/me/apps");
  const favs = (data ?? []).filter((a) => a.favorite);
  return (
    <>
      <PageHeader title="Favourites" lead="Favourites appear first on your Home page." />
      {loading && !data ? <Loading /> : <ErrorLine message={error} />}
      {data && favs.length === 0 && <Empty title="No favourites yet">Select the star next to an application to add it here.</Empty>}
      <ul className="space-y-3">{favs.map((a) => <AppRow key={a.slug} app={a} onChange={reload} />)}</ul>
    </>
  );
}
