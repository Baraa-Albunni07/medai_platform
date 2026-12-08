#!/usr/bin/env bash
# End-to-end check of clinical documentation against a running stack:
# create a patient, document every area through the backend API, change
# statuses, then verify the backend and the frontend pages show the data.
#
# Usage: tests/e2e/write_check.sh [BACKEND_URL] [FRONTEND_URL]
# Requires curl and jq. Writes fictional test data into the FHIR server.
# Backend calls use the medai-e2e service account (role arzt), see token.sh;
# frontend pages are fetched logged in as the demo users (login.sh), whose
# passwords come from DEMO_DOCTOR_PASSWORD / DEMO_NURSE_PASSWORD or .env.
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

# POST/PUT/PATCH JSON, fail on any non-2xx status, print the response body.
send() {
  local method=$1 path=$2 body=$3 response status
  response=$(curl -sS -X "$method" "$BACKEND$path" -H "$AUTH" -H "Content-Type: application/json" -d "$body" -w '\n%{http_code}')
  status=${response##*$'\n'}
  [[ $status == 2* ]] || fail "$method $path -> $status: ${response%$'\n'*}"
  echo "${response%$'\n'*}"
}

# Expect a specific error status (validation, foreign patient).
expect_status() {
  local expected=$1 method=$2 path=$3 body=$4 status
  status=$(curl -sS -o /dev/null -w '%{http_code}' -X "$method" "$BACKEND$path" -H "$AUTH" -H "Content-Type: application/json" -d "$body")
  [[ $status == "$expected" ]] || fail "$method $path: expected $expected, got $status"
  echo "ok: $method $path -> $status"
}

get() { curl -fsS -H "$AUTH" "$BACKEND$1"; }

step "login required"
for path in /patients /me; do
  status=$(curl -sS -o /dev/null -w '%{http_code}' "$BACKEND$path")
  [[ $status == 401 ]] || fail "GET $path without token: expected 401, got $status"
done
status=$(curl -sS -o /dev/null -w '%{http_code}' -X POST "$BACKEND/patients" -H "Content-Type: application/json" -d '{}')
[[ $status == 401 ]] || fail "POST /patients without token: expected 401, got $status"
[[ $(get /me | jq -r .role_label) == "Arzt" ]] || fail "service account is not a doctor"
echo "ok: 401 without token, service account acts as Arzt"

step "create patient"
patient=$(send POST /patients '{"family":"Pruefung","given":"Erika","gender":"female","birth_date":"1970-01-15","city":"Berlin","language":"de"}')
pid=$(jq -r .id <<< "$patient")
[[ $(jq -r .mrn <<< "$patient") == MEDAI-* ]] || fail "no MEDAI record number"
echo "patient $pid ($(jq -r .mrn <<< "$patient"))"

step "validation rejects bad input"
expect_status 422 POST /patients '{"family":"X","given":"Y","gender":"female","birth_date":"2999-01-01"}'
expect_status 422 POST "/patients/$pid/vitals" '{"heart_rate":1200}'

step "document every area"
eid=$(send POST "/patients/$pid/encounters" '{"class_code":"AMB","reason":{"text":"Kopfschmerzen"}}' | jq -r .id)
send POST "/patients/$pid/vitals" "{\"encounter_id\":\"$eid\",\"systolic\":145,\"diastolic\":90,\"heart_rate\":84,\"weight\":71,\"height\":168}" > /dev/null
send POST "/patients/$pid/labs" '{"code":"4548-4","value":6.8}' > /dev/null
cid=$(send POST "/patients/$pid/conditions" '{"condition":{"code":"59621000","text":"x"}}' | jq -r .id)
send POST "/patients/$pid/allergies" '{"substance":{"text":"Penicillin"},"category":"medication","criticality":"high","reaction":"Urtikaria"}' > /dev/null
mid=$(send POST "/patients/$pid/medications" "{\"medication\":{\"code\":\"314076\",\"text\":\"x\"},\"dosage\":\"1-0-0\",\"reason_condition_id\":\"$cid\"}" | jq -r .id)
send POST "/patients/$pid/careplans" "{\"title\":\"Blutdruckeinstellung\",\"activities\":[{\"text\":\"Heim-RR-Messung\"}],\"condition_ids\":[\"$cid\"]}" > /dev/null
nid=$(send POST "/patients/$pid/notes" '{"title":"Aufnahmebefund","text":"Neurologisch unauffaellig."}' | jq -r .id)

step "status changes"
send PATCH "/patients/$pid/medications/$mid" '{"status":"stopped"}' > /dev/null
send PATCH "/patients/$pid/encounters/$eid" '{"status":"finished"}' > /dev/null
send PATCH "/patients/$pid/notes/$nid" '{"status":"entered-in-error"}' > /dev/null
expect_status 422 PATCH "/patients/$pid/medications/$mid" '{"status":"resolved"}'

step "backend reads show the documentation immediately"
[[ $(get "/patients/$pid/conditions" | jq -r '.[0].display') == "Essential hypertension (disorder)" ]] || fail "condition missing"
[[ $(get "/patients/$pid/medications" | jq -r '.[0].status') == "stopped" ]] || fail "medication not stopped"
[[ $(get "/patients/$pid/medications" | jq -r '.[0].reason') == "Essential hypertension (disorder)" ]] || fail "indication missing"
[[ $(get "/patients/$pid/vitals" | jq '[.[] | select(.code.code == "39156-5")] | .[0].latest.value') == "25.2" ]] || fail "BMI not derived"
[[ $(get "/patients/$pid/allergies" | jq -r '.[0].criticality') == "high" ]] || fail "allergy missing"
[[ $(get "/patients/$pid/encounters" | jq -r '.[0].status') == "finished" ]] || fail "encounter not finished"
[[ $(get "/patients/$pid/careplans" | jq -r '.[0].title') == "Blutdruckeinstellung" ]] || fail "care plan missing"
[[ $(get "/patients/$pid/medications" | jq -r '.[0].requester') == "CI Testlauf" ]] || fail "prescriber is not the logged-in user"
[[ $(get "/patients/$pid/notes" | jq 'length') == "0" ]] || fail "note in error still visible"
echo "ok: all entries readable, statuses applied, entry in error hidden"

step "frontend requires a login"
status=$(curl -sS -o /dev/null -w '%{http_code} %{redirect_url}' "$FRONTEND/patients/$pid")
[[ $status == "307 $FRONTEND/login?returnTo="* ]] || fail "record without login: expected redirect to /login, got $status"
echo "ok: record without login redirects to /login"

step "frontend renders the new patient's record (logged in as dr.demo)"
bash "$here/login.sh" dr.demo "$DOCTOR_PW" "$JARS/doctor"
check_page() {
  local path=$1 needle=$2 jar=${3:-$JARS/doctor} page
  page=$(curl -fsS -b "$jar" "$FRONTEND$path")
  grep -qF "$needle" <<< "$page" || fail "$path does not contain '$needle'"
  echo "ok: $path shows '$needle'"
}
check_page "/patients/$pid" "Penicillin"
check_page "/patients/$pid/conditions" "Essential hypertension"
check_page "/patients/$pid/medications" "lisinopril"
check_page "/patients/$pid/careplans" "Blutdruckeinstellung"
check_page "/patients/$pid/document/vitals" "Vitalwerte erfassen"
check_page "/patients/new" "Neuen Patienten anlegen"
# Rendered link (HTML attribute). Hidden links still appear in the page's
# embedded RSC data as JSON, so match the attribute, not the label.
check_page "/patients/$pid/medications" "href=\"/patients/$pid/document/medication\""

step "roles: the nurse documents vitals but cannot prescribe"
bash "$here/login.sh" pflege.demo "$NURSE_PW" "$JARS/nurse"
check_page "/" "Jonas Beispiel" "$JARS/nurse"
check_page "/patients/$pid/document/medication" "darf keine Verordnungen dokumentieren" "$JARS/nurse"
page=$(curl -fsS -b "$JARS/nurse" "$FRONTEND/patients/$pid/medications")
! grep -qF "href=\"/patients/$pid/document/medication\"" <<< "$page" || fail "nurse sees the prescription link"
echo "ok: no prescription link for the nurse"

step "P1: explain a laboratory report for the patient (doctor releases it)"
# A Synthea patient with laboratory reports (the new test patient has none).
report_pid="" report_id=""
for candidate in $(get "/patients?page_size=20" | jq -r '.items[].id'); do
  report_id=$(get "/patients/$candidate/reports" | jq -r '.[0].id // empty')
  if [[ -n $report_id ]]; then report_pid=$candidate; break; fi
done
[[ -n $report_id ]] || fail "no patient with a laboratory report"
explanation=$(send POST "/patients/$report_pid/reports/$report_id/explanations" '{}')
eid=$(jq -r .id <<< "$explanation")
[[ $(jq -r .status <<< "$explanation") == preliminary ]] || fail "new explanation is not preliminary"
[[ $(jq '[.sentences[] | select(.origin == "model")] | length' <<< "$explanation") -gt 0 ]] || fail "explanation without model sentences"
[[ $(jq -r '.sentences[-1].text' <<< "$explanation") == "Bitte besprechen Sie"* ]] || fail "closing sentence missing"
echo "ok: explanation $eid ($(jq -r .model <<< "$explanation"), $(jq '.facts | length' <<< "$explanation") values)"
released=$(send POST "/patients/$report_pid/explanations/$eid/release" '{}')
[[ $(jq -r .status <<< "$released") == final ]] || fail "release did not make it final"
[[ $(jq -r .released_by <<< "$released") == "CI Testlauf" ]] || fail "releasing doctor not recorded"
expect_status 409 POST "/patients/$report_pid/explanations/$eid/release" '{}'
[[ $(get "/patients/$report_pid/explanations" | jq --arg id "$eid" '[.[] | select(.id == $id)] | length') == 1 ]] || fail "explanation not listed"
echo "ok: released by CI Testlauf, listed, second release refused"
check_page "/patients/$report_pid/reports" "Erklärung für Patienten"
check_page "/patients/$report_pid/reports" "geprüft von CI Testlauf"
check_page "/patients/$report_pid/explanations/$eid/print" "Ihr Laborbefund, einfach erklärt"

step "logout ends the session"
status=$(curl -sS -b "$JARS/nurse" -c "$JARS/nurse" -o /dev/null -w '%{http_code}' -X POST "$FRONTEND/auth/logout")
[[ $status == 303 ]] || fail "logout: expected 303, got $status"
status=$(curl -sS -b "$JARS/nurse" -o /dev/null -w '%{http_code}' "$FRONTEND/patients")
[[ $status == 307 ]] || fail "after logout: expected redirect to /login, got $status"
echo "ok: logged out"

echo "write check passed"
