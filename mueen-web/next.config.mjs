/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  devIndicators: false,
  // pin the project root (a lockfile higher up the disk otherwise confuses Next's root detection)
  outputFileTracingRoot: import.meta.dirname,
};
export default nextConfig;
