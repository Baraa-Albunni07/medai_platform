# HAPI FHIR server image with a minimal HTTP client for the Docker healthcheck.
#
# The official hapiproject/hapi image is distroless (no shell, no curl/wget),
# so a healthcheck has nothing to run. We copy in a single statically linked
# busybox binary and use its `wget` applet. The "-tomcat" image variant would
# ship curl, but v8.12.0-2-tomcat fails to deploy (webapps dir not writable).

FROM busybox:1.37-musl AS busybox

FROM hapiproject/hapi:v8.12.0-2
COPY --from=busybox /bin/busybox /usr/local/bin/busybox
