#!/usr/bin/env bash
# Log in to the frontend like a browser does (Authorization Code flow through
# Keycloak's login form) and store the session cookies in a cookie jar:
#
#   tests/e2e/login.sh dr.demo "$DEMO_DOCTOR_PASSWORD" /tmp/doctor.jar
#   curl -b /tmp/doctor.jar http://localhost:3000/patients
#
# Use http://localhost:3000 (the APP_URL), not 127.0.0.1: cookies are bound
# to the host name. Requires curl.
set -euo pipefail

user=$1 password=$2 jar=$3
FRONTEND="${4:-http://localhost:3000}"
fail() { echo "login.sh: $*" >&2; exit 1; }

rm -f "$jar"
c() { curl -sS -b "$jar" -c "$jar" "$@"; }

# 1. The app sends us to Keycloak (with state, nonce and PKCE challenge).
authorize=$(c -o /dev/null -w '%{redirect_url}' "$FRONTEND/auth/login")
[[ $authorize == */protocol/openid-connect/auth\?* ]] || fail "no redirect to Keycloak: $authorize"

# 2. Keycloak's login page; its form posts to a one-time action URL.
page=$(c "$authorize")
action=$(grep -o 'id="kc-form-login"[^>]*action="[^"]*"' <<< "$page" | sed 's/.*action="//; s/"$//; s/&amp;/\&/g')
[[ -n $action ]] || fail "login form not found"

# 3. Submit the credentials; Keycloak redirects back to the app's callback.
callback=$(c -o /dev/null -w '%{redirect_url}' --data-urlencode "username=$user" --data-urlencode "password=$password" "$action")
[[ $callback == "$FRONTEND/auth/callback?"* ]] || fail "login rejected for $user (no callback redirect)"

# 4. The app exchanges the code for tokens and sets the session cookie.
landing=$(c -o /dev/null -w '%{redirect_url}' "$callback")
grep -q medai_session "$jar" || fail "no session cookie after callback (went to $landing)"
echo "logged in as $user"
