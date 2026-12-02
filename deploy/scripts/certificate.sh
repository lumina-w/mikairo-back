#!/usr/bin/env bash
# Let's Encrypt certificate of an environment through the ACME webroot.
#
#   deploy/scripts/certificate.sh <stg|prod> issue   # first time, proxy up on port 80
#   deploy/scripts/certificate.sh <stg|prod> renew   # daily from cron; reloads nginx
set -Eeuo pipefail

# shellcheck source=lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

[[ $# -eq 2 ]] || { echo "usage: $0 <stg|prod> <issue|renew>" >&2; exit 2; }
load_env "$1"
[[ "$PROXY_MODE" == "tls" ]] || die "PROXY_MODE=$PROXY_MODE: the shared edge owns the certificate of $APP_DOMAIN"
require APP_DOMAIN ACME_EMAIL API_IMAGE_REPOSITORY
digest="$(cat "$STATE_DIR/$KAIRO_ENV.digest" 2>/dev/null || true)"
valid_digest "$digest" || die "no deployed digest recorded for $KAIRO_ENV; deploy first"
export API_IMAGE="$API_IMAGE_REPOSITORY@$digest"

case "$2" in
    issue)
        compose run --rm certbot certonly --webroot --webroot-path /var/www/acme \
            --domain "$APP_DOMAIN" --email "$ACME_EMAIL" --agree-tos --non-interactive
        # Restart so the TLS guard keeps the HTTPS server now that the files exist.
        compose restart proxy
        ;;
    renew)
        compose run --rm certbot renew --webroot --webroot-path /var/www/acme --quiet
        compose exec -T proxy nginx -s reload
        ;;
    *) die "second argument must be issue or renew" ;;
esac
log "certificate $2 done for $APP_DOMAIN"
