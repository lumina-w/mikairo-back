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
#
# 30-internal.conf (port 8081, /internal/ for Lúmina OS over a private network,
# LW-STD-IPI ADR-013) is served only when INTERNAL_SUBNET is set, and only
# behind the edge; INTERNAL_GATEWAY (the bridge gateway, i.e. the host) is then
# required so the server can deny it.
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

case "${INTERNAL_SUBNET:-}" in
    "")
        disable 30-internal.conf
        ;;
    */*)
        if [ "${PROXY_MODE:-tls}" != behind-edge ]; then
            echo "kairo: INTERNAL_SUBNET needs PROXY_MODE=behind-edge" >&2
            exit 1
        fi
        # The bridge gateway is the host; 30-internal.conf denies it before
        # allowing the subnet, so it must be a single IPv4 address.
        case "${INTERNAL_GATEWAY:-}" in
            "" | */* | *[!0-9.]*)
                echo "kairo: INTERNAL_SUBNET needs INTERNAL_GATEWAY, the network's gateway address (e.g. 172.30.50.1)" >&2
                exit 1
                ;;
        esac
        ;;
    *)
        echo "kairo: INTERNAL_SUBNET must be an IPv4 network such as 172.30.50.0/24" >&2
        exit 1
        ;;
esac
