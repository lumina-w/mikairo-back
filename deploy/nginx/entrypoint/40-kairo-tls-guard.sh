#!/bin/sh
# Runs inside the proxy container after the nginx image renders the templates
# (20-envsubst-on-templates.sh). Until `scripts/certificate.sh <env> issue` has
# issued a certificate, only port 80 is served so the ACME challenge works.
set -eu
cert="/etc/letsencrypt/live/${APP_DOMAIN}/fullchain.pem"
https_conf="/etc/nginx/conf.d/10-https.conf"
if [ ! -f "$cert" ] && [ -f "$https_conf" ]; then
    echo "kairo: no certificate for ${APP_DOMAIN} yet; HTTPS server disabled" >&2
    mv "$https_conf" "${https_conf}.disabled"
fi
