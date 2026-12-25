import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Permit the local IP address used by the browser to connect to the
  // development-only HMR WebSocket endpoint.
  allowedDevOrigins: ["127.0.0.1"],
};

export default nextConfig;
