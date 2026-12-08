import "server-only";

import { cookies } from "next/headers";
import { cache } from "react";

import { SESSION_COOKIE, type Session, unseal } from "@/lib/auth/session";

/**
 * The session of the current request, or null. proxy.ts has already
 * redirected requests without a session to /login and refreshed tokens that
 * were about to expire, so pages can rely on a valid access token here.
 */
export const readSession = cache(async (): Promise<Session | null> => {
  const value = (await cookies()).get(SESSION_COOKIE)?.value;
  return unseal<Session>(value);
});
