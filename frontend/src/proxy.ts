import { NextResponse, type NextRequest } from "next/server";

import { client, oidcConfig } from "@/lib/auth/oidc";
import {
  ID_TOKEN_COOKIE,
  SESSION_COOKIE,
  type Session,
  cookieOptions,
  seal,
  sessionFromTokens,
  sessionMaxAge,
  unseal,
} from "@/lib/auth/session";

// Runs before every page and API route (see config.matcher):
// - no valid session: pages redirect to /login, API routes answer 401;
// - access token about to expire: refresh it with the refresh token and pass
//   the new session both to the browser (Set-Cookie) and to this request, so
//   the page renders with a fresh token. Server Components cannot set cookies,
//   which is why refreshing happens here.
// The backend still checks every token; this is the convenience layer.

const REFRESH_MARGIN_S = 60;

export async function proxy(request: NextRequest) {
  const session = await unseal<Session>(request.cookies.get(SESSION_COOKIE)?.value);
  if (!session) return loggedOut(request);
  if (session.expiresAt - Date.now() / 1000 > REFRESH_MARGIN_S) return NextResponse.next();

  try {
    const tokens = await client.refreshTokenGrant(await oidcConfig(), session.refreshToken);
    const maxAge = sessionMaxAge(tokens);
    const sealed = await seal(sessionFromTokens(tokens, session.refreshToken), maxAge);
    request.cookies.set(SESSION_COOKIE, sealed); // this request renders with the new token
    const response = NextResponse.next({ request: { headers: request.headers } });
    response.cookies.set(SESSION_COOKIE, sealed, cookieOptions(maxAge));
    return response;
  } catch {
    // Refresh token expired (30 min idle) or Keycloak restarted: log in again.
    return loggedOut(request);
  }
}

function loggedOut(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  const response = pathname.startsWith("/api/")
    ? NextResponse.json({ detail: "Anmeldung erforderlich" }, { status: 401 })
    : NextResponse.redirect(loginUrl(request, pathname + search));
  response.cookies.delete(SESSION_COOKIE);
  response.cookies.delete(ID_TOKEN_COOKIE);
  return response;
}

function loginUrl(request: NextRequest, returnTo: string) {
  const url = new URL("/login", request.url);
  if (returnTo !== "/") url.searchParams.set("returnTo", returnTo);
  return url;
}

export const config = {
  // Everything except the login page, the login flow and static files.
  matcher: ["/((?!_next/static|_next/image|favicon\\.ico|login|auth/).*)"],
};
