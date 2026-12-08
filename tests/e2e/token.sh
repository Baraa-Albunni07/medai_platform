#!/usr/bin/env bash
# Print an access token of the medai-e2e service account (role arzt), fetched
# from Keycloak with the client credentials grant. For tests and scripts that
# call the backend API directly: curl -H "Authorization: Bearer $(tests/e2e/token.sh)"
#
# Reads KEYCLOAK_URL (default http://127.0.0.1:8081) and
# KEYCLOAK_E2E_CLIENT_SECRET from the environment, else from .env.
set -euo pipefail

root="$(cd "$(dirname "$0")/../.." && pwd)"
from_env_file() { grep -E "^$1=" "$root/.env" 2>/dev/null | tail -1 | cut -d= -f2-; }

KEYCLOAK_URL="${KEYCLOAK_URL:-http://127.0.0.1:$(from_env_file KEYCLOAK_PORT || true)}"
[[ $KEYCLOAK_URL == "http://127.0.0.1:" ]] && KEYCLOAK_URL="http://127.0.0.1:8081"
secret="${KEYCLOAK_E2E_CLIENT_SECRET:-$(from_env_file KEYCLOAK_E2E_CLIENT_SECRET)}"
[[ -n $secret ]] || { echo "KEYCLOAK_E2E_CLIENT_SECRET not set" >&2; exit 1; }

response=$(curl -fsS "$KEYCLOAK_URL/realms/medai/protocol/openid-connect/token" \
  --data-urlencode grant_type=client_credentials \
  --data-urlencode client_id=medai-e2e \
  --data-urlencode "client_secret=$secret")
jq -er .access_token <<< "$response"
