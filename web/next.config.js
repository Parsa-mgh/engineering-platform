/** @type {import('next').NextConfig} */
const apiOrigin = (process.env.API_INTERNAL_URL ?? "http://api:8000").replace(/\/$/, "");
const nextConfig = {
  poweredByHeader: false,
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${apiOrigin}/api/:path*` },
      { source: "/health", destination: `${apiOrigin}/health` }
    ];
  }
};
module.exports = nextConfig;
