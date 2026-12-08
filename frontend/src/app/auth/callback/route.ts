import { NextResponse, type NextRequest } from "next/server";

import { APP_URL, client, oidcConfig } from "@/lib/auth/oidc";
import {
  ID_TOKEN_COOKIE,
  LOGIN_COOKIE,
  type LoginTransaction,
  SESSION_COOKIE,
  cookieOptions,
  seal,
  sessionFromTokens,
  sessionMaxAge,
  unseal,
} from "@/lib/auth/session";

// Step 2 of the login: Keycloak sends the browser back with a one-time code.
// The server exchanges it for tokens (with client secret and PKCE verifier);
// openid-client checks state, nonce, issuer and audience of the ID token.
// The tokens go into encrypted httpOnly cookies, never to the page.

export async function GET(request: NextRequest) {
  const transaction = await unseal<LoginTransaction>(request.cookies.get(LOGIN_COOKIE)?.value);
  if (!transaction) return fail(request, "expired");

  // The URL Keycloak redirected to, on the public address (the request may
  // arrive under a container-internal host name).
  const currentUrl = new URL(request.nextUrl.pathname + request.nextUrl.search, APP_URL);
  let tokens;
  try {
    tokens = await client.authorizationCodeGrant(await oidcConfig(), currentUrl, {
      pkceCodeVerifier: transaction.verifier,
      expectedState: transaction.state,
      expectedNonce: transaction.nonce,
      idTokenExpected: true,
    });
  } catch {
    return fail(request, "failed");
  }

  const maxAge = sessionMaxAge(tokens);
  const response = NextResponse.redirect(new URL(transaction.returnTo, APP_URL));
  response.cookies.set(SESSION_COOKIE, await seal(sessionFromTokens(tokens), maxAge), cookieOptions(maxAge));
  if (tokens.id_token) {
    response.cookies.set(ID_TOKEN_COOKIE, await seal({ idToken: tokens.id_token }, maxAge), cookieOptions(maxAge));
  }
  response.cookies.set(LOGIN_COOKIE, "", cookieOptions(0, "/auth"));
  return response;
}

function fail(request: NextRequest, reason: string) {
  const response = NextResponse.redirect(new URL(`/login?error=${reason}`, APP_URL));
  response.cookies.set(LOGIN_COOKIE, "", cookieOptions(0, "/auth"));
  return response;
}
