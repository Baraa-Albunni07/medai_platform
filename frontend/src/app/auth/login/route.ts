import { NextResponse, type NextRequest } from "next/server";

import { REDIRECT_URI, client, oidcConfig } from "@/lib/auth/oidc";
import { LOGIN_COOKIE, type LoginTransaction, cookieOptions, safeReturnTo, seal } from "@/lib/auth/session";

// Step 1 of the login (Authorization Code flow with PKCE): send the browser to
// Keycloak's login page. state, nonce and the PKCE verifier are random values
// kept in a short-lived encrypted cookie; the callback checks them, so a
// forged or replayed answer from "Keycloak" is rejected.

const LOGIN_TIMEOUT_S = 600;

export async function GET(request: NextRequest) {
  let config;
  try {
    config = await oidcConfig();
  } catch {
    return NextResponse.redirect(new URL("/login?error=unavailable", request.url));
  }
  const transaction: LoginTransaction = {
    state: client.randomState(),
    nonce: client.randomNonce(),
    verifier: client.randomPKCECodeVerifier(),
    returnTo: safeReturnTo(request.nextUrl.searchParams.get("returnTo")),
  };
  const url = client.buildAuthorizationUrl(config, {
    redirect_uri: REDIRECT_URI,
    scope: "openid profile",
    state: transaction.state,
    nonce: transaction.nonce,
    code_challenge: await client.calculatePKCECodeChallenge(transaction.verifier),
    code_challenge_method: "S256",
    ui_locales: "de",
  });
  const response = NextResponse.redirect(url);
  response.cookies.set(
    LOGIN_COOKIE,
    await seal(transaction, LOGIN_TIMEOUT_S),
    cookieOptions(LOGIN_TIMEOUT_S, "/auth"),
  );
  return response;
}
