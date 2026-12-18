import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Transiciones nativas entre vistas (React <ViewTransition>).
  experimental: { viewTransition: true },
};

export default nextConfig;
