// OpenID Connect client for Keycloak (openid-client, a certified OIDC library).
//
// Addresses: tokens name the issuer the browser uses (http://localhost:8081/...).
// Inside docker compose this server reaches Keycloak as http://keycloak:8080,
// so requests to the public address are rewritten to the internal one
// (OIDC_INTERNAL_URL). Run outside Docker, both are the same and nothing is
// rewritten. Keycloak answers token and key requests on the address asked.

import * as client from "openid-client";

const ISSUER = (process.env.OIDC_ISSUER ?? "http://localhost:8081/realms/medai").replace(/\/$/, "");
const INTERNAL = (process.env.OIDC_INTERNAL_URL ?? "").replace(/\/$/, "");
export const CLIENT_ID = process.env.OIDC_CLIENT_ID ?? "medai-web";
export const APP_URL = (process.env.APP_URL ?? "http://localhost:3000").replace(/\/$/, "");
export const REDIRECT_URI = `${APP_URL}/auth/callback`;

let configuration: Promise<client.Configuration> | null = null;

/** Discovered once per server process; retried on the next call after a failure. */
export function oidcConfig(): Promise<client.Configuration> {
  configuration ??= discover().catch((error) => {
    configuration = null;
    throw error;
  });
  return configuration;
}

async function discover(): Promise<client.Configuration> {
  const rewrite: client.CustomFetch = (url, options) =>
    fetch(INTERNAL && url.startsWith(ISSUER) ? INTERNAL + url.slice(ISSUER.length) : url, options as RequestInit);
  const config = await client.discovery(
    new URL(ISSUER),
    CLIENT_ID,
    process.env.OIDC_CLIENT_SECRET ?? "",
    undefined,
    {
      [client.customFetch]: rewrite,
      // Plain HTTP is only acceptable because everything runs on localhost.
      execute: ISSUER.startsWith("http://") ? [client.allowInsecureRequests] : [],
    },
  );
  config[client.customFetch] = rewrite;
  return config;
}

export { client };
