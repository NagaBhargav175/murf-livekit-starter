import type { NextConfig } from 'next';
import path from 'path';

const nextConfig: NextConfig = {
  // hide the dev-mode badge in the corner so demo recordings stay clean
  devIndicators: false,
  outputFileTracingRoot: path.resolve(__dirname),
  turbopack: {
    root: path.resolve(__dirname),
  },
  eslint: {
    // These warnings come from upstream LiveKit/AI UI components, not our code.
    ignoreDuringBuilds: true,
  },
};

export default nextConfig;
