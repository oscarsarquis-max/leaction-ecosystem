import { readFileSync } from "fs";
import { join } from "path";
import type { NextConfig } from "next";

function requireGatewayInternal(): string {
  const raw = String(process.env.HUB_GATEWAY_INTERNAL_URL || "")
    .trim()
    .replace(/\/$/, "");
  if (!raw) {
    throw new Error(
      "HUB_GATEWAY_INTERNAL_URL ausente — o rewrite /hub-api exige essa variável no build."
    );
  }
  return raw;
}

function readGitSha(): string {
  for (const key of ["GIT_SHA", "SOURCE_COMMIT", "GITHUB_SHA", "COMMIT_SHA"]) {
    const val = String(process.env[key] || "").trim();
    if (val) return val.slice(0, 12);
  }
  try {
    const fromFile = readFileSync(join(/*turbopackIgnore: true*/ process.cwd(), "GIT_SHA"), "utf8").trim();
    if (fromFile) return fromFile.slice(0, 12);
  } catch {
    /* arquivo gerado no prebuild */
  }
  return "";
}

const gatewayInternal = requireGatewayInternal();
const gitSha = readGitSha();

/** Proxy runtime PanelDX desabilitado por padrão — catálogo vem do push CRM → Hub. */
const paneldxApiInternal = (process.env.PANELDX_API_INTERNAL_URL || "").replace(/\/$/, "");

const nextConfig: NextConfig = {
  reactCompiler: true,
  allowedDevOrigins: ["*"],
  env: gitSha ? { GIT_SHA: gitSha } : {},
  images: {
    remotePatterns: [
      { protocol: "https", hostname: "http2.mlstatic.com" },
      { protocol: "https", hostname: "mla-s1-p.mlstatic.com" },
      { protocol: "https", hostname: "mla-s2-p.mlstatic.com" },
    ],
    localPatterns: [{ pathname: "/brands/**" }],
    dangerouslyAllowSVG: true,
    contentSecurityPolicy: "default-src 'self'; script-src 'none'; sandbox;",
  },
  async rewrites() {
    const rules: { source: string; destination: string }[] = [
      {
        source: "/hub-api/:path*",
        destination: `${gatewayInternal}/:path*`,
      },
      // Webhooks MP / IPN na URL pública (mesmo com gatekeeper bloqueando o UI)
      {
        source: "/webhooks/:path*",
        destination: `${gatewayInternal}/webhooks/:path*`,
      },
      // Micro-CMS uploads (relativo /images/...) — Hub FE e satélites via PUBLIC_URL
      {
        source: "/images/:path*",
        destination: `${gatewayInternal}/images/:path*`,
      },
      // marketplace-api/* → route handlers Next.js (offers, image). Não reescrever para Flask.
    ];

    if (paneldxApiInternal) {
      rules.push({
        source: "/paneldx-api/:path*",
        destination: `${paneldxApiInternal}/:path*`,
      });
    }

    return rules;
  },
};

export default nextConfig;
