#!/bin/sh
# Render the nginx config with the Orthanc login as a Basic auth header.
set -eu

: "${ORTHANC_USERNAME:?ORTHANC_USERNAME is not set}"
: "${ORTHANC_PASSWORD:?ORTHANC_PASSWORD is not set}"
: "${ORTHANC_URL:=http://orthanc:8042}"

ORTHANC_AUTH="$(printf '%s:%s' "$ORTHANC_USERNAME" "$ORTHANC_PASSWORD" | base64 | tr -d '\n')"
export ORTHANC_AUTH ORTHANC_URL

# Only our own variables are substituted; nginx variables like $http_host stay.
envsubst '${PORT} ${ORTHANC_AUTH} ${ORTHANC_URL}' \
  < /usr/src/medai.conf.template > /etc/nginx/conf.d/default.conf

exec "$@"
