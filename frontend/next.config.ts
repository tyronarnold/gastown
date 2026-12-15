import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Static export: `next build` emits out/, which FastAPI serves at "/".
  output: "export",
  images: { unoptimized: true },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
