#!/usr/bin/env bash
# End-to-end check of the ECG record and the K1 AI analysis against a running
# stack with imported ECGs (docker compose run --rm ecg-import):
#   - a patient's ECG has 12 leads and its original report;
#   - an AI analysis is created through the backend (the K1 module writes a
#     preliminary DiagnosticReport; in CI with its fake model), listed, and
#     shown in the ECG tab; the original report stays the ECG's report;
#   - the nurse sees the analysis but no analyse button;
#   - release works once (409 the second time); a discarded analysis is hidden.
#
# Usage: tests/e2e/ecg_check.sh [BACKEND_URL] [FRONTEND_URL]
# Requires curl and jq. Backend calls use the medai-e2e service account (role
# arzt), see token.sh; pages are fetched as the demo users (login.sh).
set -euo pipefail

BACKEND="${1:-http://127.0.0.1:8000}"
FRONTEND="${2:-http://localhost:3000}"
here="$(cd "$(dirname "$0")" && pwd)"
from_env_file() { grep -E "^$1=" "$here/../../.env" 2>/dev/null | tail -1 | cut -d= -f2-; }
DOCTOR_PW="${DEMO_DOCTOR_PASSWORD:-$(from_env_file DEMO_DOCTOR_PASSWORD)}"
NURSE_PW="${DEMO_NURSE_PASSWORD:-$(from_env_file DEMO_NURSE_PASSWORD)}"
JARS="$(mktemp -d)"
trap 'rm -rf "$JARS"' EXIT
TOKEN="${TOKEN:-$(bash "$here/token.sh")}"
AUTH="Authorization: Bearer $TOKEN"

step() { echo "--- $*"; }
fail() { echo "FAIL: $*" >&2; exit 1; }
get() { curl -fsS -H "$AUTH" "$BACKEND$1"; }

# POST without body; fail unless the status matches, print the response body.
post() {
  local expected=$1 path=$2 response status
  response=$(curl -sS -X POST "$BACKEND$path" -H "$AUTH" -w '\n%{http_code}')
  status=${response##*$'\n'}
  [[ $status == "$expected" ]] || fail "POST $path: expected $expected, got $status: ${response%$'\n'*}"
  echo "${response%$'\n'*}"
}

step "find a patient with an imported ECG"
patient="" ecg=""
for id in $(get "/patients?page_size=50" | jq -r '.items[].id'); do
  ecg=$(get "/patients/$id/ecgs" | jq -r '.[0].id // empty')
  if [[ -n $ecg ]]; then patient=$id; break; fi
done
[[ -n $ecg ]] || fail "no patient with an imported ECG"
original=$(get "/patients/$patient/ecgs" | jq -r --arg e "$ecg" '.[] | select(.id == $e) | .report_id')
[[ -n $original && $original != null ]] || fail "ECG $ecg has no original report"
leads=$(get "/patients/$patient/ecgs/$ecg" | jq '.leads | length')
[[ $leads == 12 ]] || fail "ECG $ecg: expected 12 leads, got $leads"
echo "ok: patient $patient, ECG $ecg with 12 leads and report $original"

step "create an AI analysis"
analysis=$(post 201 "/patients/$patient/ecgs/$ecg/analyses")
id=$(jq -r .id <<< "$analysis")
[[ $(jq -r .status <<< "$analysis") == preliminary ]] || fail "new analysis is not preliminary"
[[ $(jq '.findings | length' <<< "$analysis") == 6 ]] || fail "expected six findings"
[[ $(jq -r .ecg_id <<< "$analysis") == "$ecg" ]] || fail "analysis does not point to the ECG"
jq -e '.evidence | length == 6' <<< "$analysis" > /dev/null || fail "expected evidence for six findings"
jq -e '.rhythm.heart_rate' <<< "$analysis" > /dev/null || fail "no measured heart rate"
listed=$(get "/patients/$patient/ecgs/$ecg/analyses" | jq -r '.[].id')
grep -qx "$id" <<< "$listed" || fail "analysis $id not listed"
after=$(get "/patients/$patient/ecgs" | jq -r --arg e "$ecg" '.[] | select(.id == $e) | .report_id')
[[ $after == "$original" ]] || fail "the ECG's report changed from $original to $after"
expect=$(curl -sS -o /dev/null -w '%{http_code}' -X POST -H "$AUTH" "$BACKEND/patients/$patient/ecgs/does-not-exist/analyses")
[[ $expect == 404 ]] || fail "unknown ECG: expected 404, got $expect"
echo "ok: analysis $id preliminary, listed, original report unchanged"

step "ECG tab as doctor and as nurse"
bash "$here/login.sh" dr.demo "$DOCTOR_PW" "$JARS/doctor"
page=$(curl -fsS -b "$JARS/doctor" "$FRONTEND/patients/$patient/ecg")
grep -q "Vorläufig – nicht freigegeben" <<< "$page" || fail "doctor: analysis not shown"
grep -q "Erneut analysieren" <<< "$page" || fail "doctor: no analyse button"
bash "$here/login.sh" pflege.demo "$NURSE_PW" "$JARS/nurse"
page=$(curl -fsS -b "$JARS/nurse" "$FRONTEND/patients/$patient/ecg")
grep -q "Vorläufig – nicht freigegeben" <<< "$page" || fail "nurse: analysis not shown"
! grep -q "Erneut analysieren" <<< "$page" || fail "nurse sees the analyse button"
echo "ok: doctor and nurse see the analysis, only the doctor may analyse"

step "release once, discard another"
released=$(post 200 "/patients/$patient/ecg-analyses/$id/release")
[[ $(jq -r .status <<< "$released") == final ]] || fail "released analysis is not final"
jq -e '.released_by' <<< "$released" > /dev/null || fail "no releasing doctor"
post 409 "/patients/$patient/ecg-analyses/$id/release" > /dev/null
second=$(post 201 "/patients/$patient/ecgs/$ecg/analyses" | jq -r .id)
post 204 "/patients/$patient/ecg-analyses/$second/discard" > /dev/null
listed=$(get "/patients/$patient/ecgs/$ecg/analyses" | jq -r '.[].id')
grep -qx "$id" <<< "$listed" || fail "released analysis no longer listed"
! grep -qx "$second" <<< "$listed" || fail "discarded analysis still listed"
page=$(curl -fsS -b "$JARS/doctor" "$FRONTEND/patients/$patient/ecg")
grep -q "Freigegeben" <<< "$page" || fail "released analysis not shown as released"
echo "ok: released $id (second release refused), discarded $second"

echo "ECG and K1 checks passed"
