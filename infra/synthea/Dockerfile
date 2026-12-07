# Synthea synthetic patient generator (https://github.com/synthetichealth/synthea)
# License: Apache 2.0. Runs in a container so no local Java install is needed.

FROM eclipse-temurin:21-jre

ARG SYNTHEA_VERSION=v4.0.0
ARG SYNTHEA_SHA256=ed43c20ad40ba5c3bc724503a5af032715fe3c491620b766148e7c2361e6ecc1

ADD https://github.com/synthetichealth/synthea/releases/download/${SYNTHEA_VERSION}/synthea-with-dependencies.jar /opt/synthea/synthea.jar
# Verify the download against the checksum published on the GitHub release.
RUN echo "${SYNTHEA_SHA256}  /opt/synthea/synthea.jar" | sha256sum -c -

WORKDIR /work

# Clear previous FHIR output first: Synthea appends files, and stale bundles
# from an earlier run would otherwise be imported too.
ENTRYPOINT ["sh", "-c", "rm -rf /work/output/fhir && exec java -jar /opt/synthea/synthea.jar -c /work/synthea.properties \"$@\"", "synthea"]
