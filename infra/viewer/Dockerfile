# OHIF medical image viewer, served together with a read-only DICOMweb proxy
# to Orthanc. The browser talks only to this container; the Orthanc login is
# added by nginx and never reaches the browser.

FROM ohif/app:v3.13.18

USER root
COPY nginx.conf.template /usr/src/medai.conf.template
COPY app-config.js /usr/share/nginx/html/app-config.js
COPY entrypoint.sh /usr/src/medai-entrypoint.sh
# nginx serves pre-compressed files ("gzip_static always"): refresh the .gz of
# our config, or the image's original (empty) config would be served instead.
RUN gzip -kf /usr/share/nginx/html/app-config.js \
 && chmod 0755 /usr/src/medai-entrypoint.sh \
 && chown nginx /usr/share/nginx/html/app-config.js /usr/share/nginx/html/app-config.js.gz
USER nginx

ENV PORT=8080
EXPOSE 8080
ENTRYPOINT ["/usr/src/medai-entrypoint.sh"]
CMD ["nginx", "-g", "daemon off;"]
