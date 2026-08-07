import type { NextConfig } from "next";

const isGithubPages = process.env.GITHUB_PAGES === "true";

const nextConfig: NextConfig = {
  output: "export",
  images: {
    unoptimized: true,
  },
  basePath: isGithubPages ? "/image-monitoring" : undefined,
  assetPrefix: isGithubPages ? "/image-monitoring/" : undefined,
};

export default nextConfig;
