import { NextResponse, type NextRequest } from "next/server";

import { APP_URL, CLIENT_ID, client, oidcConfig } from "@/lib/auth/oidc";
import { ID_TOKEN_COOKIE, SESSION_COOKIE, cookieOptions, unseal } from "@/lib/auth/session";

// Logout (POST from the header button): delete the session cookies and end
// the Keycloak session too, so the next login asks for the password again.
// The ID token tells Keycloak which session to end without a confirmation page.

export async function POST(request: NextRequest) {
  const stored = await unseal<{ idToken: string }>(request.cookies.get(ID_TOKEN_COOKIE)?.value);
  const afterLogout = `${APP_URL}/login?abgemeldet=1`;
  let target: URL;
  try {
    target = client.buildEndSessionUrl(await oidcConfig(), {
      post_logout_redirect_uri: afterLogout,
      ...(stored ? { id_token_hint: stored.idToken } : { client_id: CLIENT_ID }),
    });
  } catch {
    target = new URL(afterLogout); // Keycloak unreachable: at least end the local session
  }
  // 303: the browser follows with GET, not by re-sending the POST.
  const response = NextResponse.redirect(target, 303);
  for (const name of [SESSION_COOKIE, ID_TOKEN_COOKIE]) response.cookies.set(name, "", cookieOptions(0));
  return response;
}

export function GET(request: NextRequest) {
  return NextResponse.redirect(new URL("/", request.url));
}
