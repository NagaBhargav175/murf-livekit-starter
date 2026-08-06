import type { NextConfig } from 'next';

const nextConfig: NextConfig = {
  // hide the dev-mode badge in the corner so demo recordings stay clean
  devIndicators: false,
  eslint: {
    // These warnings come from upstream LiveKit/AI UI components, not our code.
    ignoreDuringBuilds: true,
  },
};

export default nextConfig;
