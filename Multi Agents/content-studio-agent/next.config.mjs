// On Vercel, vercel.json sends /api, /mcp and /health to the Python function.
// Locally, run `uvicorn server.main:app --port 8000` and these rewrites do the same.
// STATIC_EXPORT=1 (the Docker/Render build) writes plain files to out/, which the FastAPI server serves.
const nextConfig = {
  ...(process.env.STATIC_EXPORT ? { output: "export", trailingSlash: true } : {}),
  async rewrites() {
    if (process.env.VERCEL || process.env.STATIC_EXPORT) return [];
    const target = process.env.API_ORIGIN || "http://127.0.0.1:8000";
    return [
      { source: "/api/:path*", destination: `${target}/api/:path*` },
      { source: "/mcp/:path*", destination: `${target}/mcp/:path*` },
      { source: "/health", destination: `${target}/health` },
    ];
  },
};
export default nextConfig;
