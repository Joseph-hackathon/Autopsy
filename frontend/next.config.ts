import type { NextConfig } from "next";

// Where the FastAPI backend lives. The browser always calls same-origin
// `/api/*`; Next proxies those requests to this host, so no CORS or public
// backend URL is needed in the client bundle.
const API_URL = (process.env.API_URL || "http://127.0.0.1:8010").replace(/\/+$/, "");

const nextConfig: NextConfig = {
  // baseline browser protections on every page
  async headers() {
    return [{
      source: "/:path*",
      headers: [
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
        { key: "X-Frame-Options", value: "SAMEORIGIN" },
        { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=()" },
      ],
    }];
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_URL}/api/:path*` }];
  },
};

export default nextConfig;
