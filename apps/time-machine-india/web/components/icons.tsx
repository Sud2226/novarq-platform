const PATHS: Record<string, string> = {
  home: "M4 11l8-7 8 7v8a1 1 0 0 1-1 1h-5v-6h-4v6H5a1 1 0 0 1-1-1z",
  create: "M12 5v14M5 12h14",
  reel: "M4 6a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2zM10 9l5 3-5 3z",
  image: "M4 6a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2zM4 16l4.5-4.5L13 16l3-3 4 4M15.5 8.5h.01",
  carousel: "M7 5h10v14H7zM3 8v8M21 8v8",
  storyboard: "M5 4h9l5 5v11H5zM14 4v5h5M8.5 13h7M8.5 16.5h5",
  story: "M8 3h8a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H8a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1zM10 6h4",
  package: "M4 8l8-4 8 4v8l-8 4-8-4zM4 8l8 4 8-4M12 12v8",
  trends: "M4 17l5-5 4 3 7-8M15 7h5v5",
  folder: "M4 7a1 1 0 0 1 1-1h4l2 2h8a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1z",
  brand: "M12 4a8 8 0 1 0 0 16c1.5 0 2-1 1.6-2.2-.4-1.300.6-2.300 1.900-2.300H18a2 2 0 0 0 2-2A8.500 8.500 0 0 0 12 4zM8 11h.01M12 8h.01M16 11h.01",
  calendar: "M5 6h14v14H5zM5 10h14M9 4v4M15 4v4",
  sent: "M20 4L10 14M20 4l-6 16-4-6-6-4z",
  chart: "M5 20V10M12 20V4M19 20v-7",
  settings: "M4 7h10M18 7h2M4 17h2M10 17h10M14 7a2 2 0 1 0 4 0 2 2 0 1 0-4 0M6 17a2 2 0 1 0 4 0 2 2 0 1 0-4 0",
  search: "M5 11a6 6 0 1 0 12 0 6 6 0 1 0-12 0M20 20l-4.500-4.500",
  list: "M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01",
  check: "M5 12.500l4.500 4.500L19 7.500",
  camera: "M4 8h3l2-2h6l2 2h3v11H4zM9 13a3 3 0 1 0 6 0 3 3 0 1 0-6 0",
  back: "M10 6l-6 6 6 6M4 12h16",
  clock: "M4 12a8 8 0 1 0 16 0 8 8 0 1 0-16 0M12 7.500V12l3 2",
};

export function Icon({ name }: { name: string }) {
  return <svg className="ico" viewBox="0 0 24 24" aria-hidden="true"><path d={PATHS[name] ?? PATHS.folder} /></svg>;
}
