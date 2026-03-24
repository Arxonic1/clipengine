import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Allow large video uploads (2GB)
  experimental: {
    serverActions: {
      bodySizeLimit: "2gb",
    },
  },
  // better-sqlite3 is a native module, must be external
  serverExternalPackages: ["better-sqlite3"],
};

export default nextConfig;
