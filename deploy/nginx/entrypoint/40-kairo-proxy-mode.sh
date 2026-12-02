#!/bin/sh
# Runs inside the proxy container after the nginx image renders the templates
# (20-envsubst-on-templates.sh) and keeps only the servers of PROXY_MODE:
#
#   tls          the proxy owns ports 80 and 443 and terminates TLS itself
#                (00-http.conf + 10-https.conf). Until
#                `scripts/certificate.sh <env> issue` has issued a certificate,
#                only port 80 is served so the ACME challenge works.
#   behind-edge  a shared edge proxy on the VPS terminates TLS and forwards
#                plain HTTP to port 80 over a Docker network (20-edge.conf).
set -eu
conf="/etc/nginx/conf.d"

disable() {
    if [ -f "$conf/$1" ]; then
        mv "$conf/$1" "$conf/$1.disabled"
    fi
}

case "${PROXY_MODE:-tls}" in
    tls)
        disable 20-edge.conf
        cert="/etc/letsencrypt/live/${APP_DOMAIN}/fullchain.pem"
        if [ ! -f "$cert" ] && [ -f "$conf/10-https.conf" ]; then
            echo "kairo: no certificate for ${APP_DOMAIN} yet; HTTPS server disabled" >&2
            disable 10-https.conf
        fi
        ;;
    behind-edge)
        case "${EDGE_SUBNET:-}" in
            */*) ;;
            *)
                echo "kairo: PROXY_MODE=behind-edge needs EDGE_SUBNET (the edge network, e.g. 172.30.30.0/24)" >&2
                exit 1
                ;;
        esac
        disable 00-http.conf
        disable 10-https.conf
        ;;
    *)
        echo "kairo: PROXY_MODE must be tls or behind-edge, got '${PROXY_MODE}'" >&2
        exit 1
        ;;
esac
