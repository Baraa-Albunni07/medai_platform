// Encrypted session cookies (server side only; also used by proxy.ts).
//
// The browser never sees a token: it holds only cookies whose content is
// encrypted with SESSION_SECRET (JWE, AES-256-GCM) and marked httpOnly, so
// page scripts cannot read them. Two cookies:
//   medai_session  access + refresh token (sent to the backend as Bearer)
//   medai_idt      ID token, needed only to end the Keycloak session at logout
// Keeping the ID token apart keeps each cookie below the 4 KB browser limit.
// A third, short-lived cookie carries the login transaction (state, nonce,
// PKCE verifier) from /auth/login to /auth/callback.

import { EncryptJWT, jwtDecrypt, type JWTPayload } from "jose";

export const SESSION_COOKIE = "medai_session";
export const ID_TOKEN_COOKIE = "medai_idt";
export const LOGIN_COOKIE = "medai_login";

export type Session = {
  accessToken: string;
  refreshToken: string;
  /** Access token expiry, seconds since epoch. */
  expiresAt: number;
};

export type LoginTransaction = {
  state: string;
  nonce: string;
  verifier: string;
  returnTo: string;
};

export function sessionKey(secret = process.env.SESSION_SECRET ?? ""): Uint8Array {
  const key = Buffer.from(secret, "base64url");
  if (key.length !== 32) {
    throw new Error("SESSION_SECRET must be 32 random bytes, base64url-encoded (openssl rand -base64 32 | tr '+/' '-_' | tr -d '=')");
  }
  return new Uint8Array(key);
}

/** Encrypt any JSON value into a compact JWE that expires after maxAgeS seconds. */
export async function seal(data: object, maxAgeS: number, key = sessionKey()): Promise<string> {
  return new EncryptJWT({ data } as JWTPayload)
    .setProtectedHeader({ alg: "dir", enc: "A256GCM" })
    .setIssuedAt()
    .setExpirationTime(`${Math.max(1, Math.floor(maxAgeS))}s`)
    .encrypt(key);
}

/** Decrypt a value from seal(); null if missing, tampered with or expired. */
export async function unseal<T>(value: string | undefined, key = sessionKey()): Promise<T | null> {
  if (!value) return null;
  try {
    const { payload } = await jwtDecrypt(value, key);
    return (payload.data as T) ?? null;
  } catch {
    return null;
  }
}

/**
 * Where to go after login: only paths on this site, never another host
 * ("//evil.example" or "/\evil.example" would leave the site).
 */
export function safeReturnTo(value: string | null | undefined): string {
  if (!value || !value.startsWith("/") || value.startsWith("//") || value.startsWith("/\\")) return "/";
  if (value.startsWith("/login") || value.startsWith("/auth/")) return "/";
  return value;
}

/** Cookie attributes: httpOnly, SameSite=Lax (sent on the redirect back from Keycloak). */
export function cookieOptions(maxAgeS: number, path = "/") {
  return {
    httpOnly: true,
    sameSite: "lax" as const,
    secure: (process.env.APP_URL ?? "").startsWith("https://"),
    path,
    maxAge: Math.max(0, Math.floor(maxAgeS)),
  };
}

/** Session from a token response (login or refresh). */
export function sessionFromTokens(
  tokens: { access_token: string; refresh_token?: string; expires_in?: number },
  previousRefreshToken?: string,
  now = Date.now() / 1000,
): Session {
  const refreshToken = tokens.refresh_token ?? previousRefreshToken;
  if (!refreshToken) throw new Error("Token response without refresh token");
  return {
    accessToken: tokens.access_token,
    refreshToken,
    expiresAt: Math.floor(now + (tokens.expires_in ?? 300)),
  };
}

/** Lifetime of the session cookie: as long as Keycloak's refresh token is valid. */
export function sessionMaxAge(tokens: object): number {
  // Keycloak-specific field, not part of the OAuth token response type.
  const value = Number((tokens as { refresh_expires_in?: unknown }).refresh_expires_in);
  return Number.isFinite(value) && value > 0 ? value : 1800;
}
