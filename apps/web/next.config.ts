import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Allow large video uploads (2GB)
  experimental: {
    serverActions: {
      bodySizeLimit: "2gb",
    },
  },
  // Allow video thumbnails and Supabase storage images
  images: {
    remotePatterns: [
      {
        protocol: "https",
        hostname: "*.supabase.co",
        pathname: "/storage/v1/object/**",
      },
    ],
  },
};

export default nextConfig;
