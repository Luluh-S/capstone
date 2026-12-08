/** @type {import('next').NextConfig} */
// output: "export" builds a static site (out/), hosted on Azure Static Web Apps. The app has no server code:
// it talks to the backend at NEXT_PUBLIC_RAG_URL, which is baked in at build time.
const nextConfig = { reactStrictMode: true, devIndicators: false, output: "export", trailingSlash: true, images: { unoptimized: true } };
export default nextConfig;
