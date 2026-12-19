/** @type {import('next').NextConfig} */

// Fail the Preview build rather than silently shipping a frontend that calls
// the production API. NEXT_PUBLIC_* values are inlined by Next.js at build
// time, so validating here checks the exact value that will reach the browser.
if (process.env.VERCEL_ENV === "preview") {
  const configuredApi = process.env.NEXT_PUBLIC_KFI_API_URL?.trim();
  if (!configuredApi) {
    throw new Error(
      "Preview deployment blocked: NEXT_PUBLIC_KFI_API_URL must point to the isolated staging API.",
    );
  }

  let apiUrl;
  try {
    apiUrl = new URL(configuredApi);
  } catch {
    throw new Error(
      "Preview deployment blocked: NEXT_PUBLIC_KFI_API_URL must be an absolute HTTPS URL.",
    );
  }

  if (
    apiUrl.protocol !== "https:" ||
    !apiUrl.hostname.endsWith(".onrender.com") ||
    apiUrl.hostname === "kyalo-football-intelligence-1.onrender.com"
  ) {
    throw new Error(
      "Preview deployment blocked: NEXT_PUBLIC_KFI_API_URL must use the separate non-production Render staging service.",
    );
  }
}

const nextConfig = {
  output: "standalone",
  poweredByHeader: false
};
export default nextConfig;
