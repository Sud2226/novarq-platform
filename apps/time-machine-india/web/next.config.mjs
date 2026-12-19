/** @type {import('next').NextConfig} */
// NEXT_BASE_PATH is set only when the studio runs on the NOVARQ platform (e.g. /timemachine).
// Standalone installs leave it empty and serve the studio at the domain root, as before.
const basePath = process.env.NEXT_BASE_PATH || "";

const nextConfig = {
  output: "standalone",
  reactStrictMode: true,
  ...(basePath ? { basePath } : {}),
};

export default nextConfig;
