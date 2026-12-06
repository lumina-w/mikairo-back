#!/usr/bin/env bash
# Deploy one image digest to an environment (vps-hostinger.md, Images and deployment).
#
#   deploy/scripts/deploy.sh <stg|prod> sha256:<64 hex>
#   deploy/scripts/deploy.sh <stg|prod> --rollback
#
# Steps: pull the image by digest, start db and redis, back up the database,
# run the migrations, start api, worker and beat on the new image, reload the
# proxy, check health. When anything after the migrations fails, the previous
# digest is started again (migrations are backward compatible for one release).
# The digest that passed is stored in deploy/state/<env>.digest.
set -Eeuo pipefail

# shellcheck source=lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

usage() {
    echo "usage: $0 <stg|prod> <sha256:digest | --rollback>" >&2
    exit 2
}

[[ $# -eq 2 ]] || usage
load_env "$1"
require API_IMAGE_REPOSITORY APP_DOMAIN ADMIN_URL_PATH POSTGRES_DB POSTGRES_USER POSTGRES_PASSWORD

mkdir -p "$STATE_DIR"
current_file="$STATE_DIR/$KAIRO_ENV.digest"
previous_file="$STATE_DIR/$KAIRO_ENV.previous"
current="$(cat "$current_file" 2>/dev/null || true)"

rollback=false
if [[ "$2" == "--rollback" ]]; then
    rollback=true
    digest="$(cat "$previous_file" 2>/dev/null || true)"
    valid_digest "$digest" || die "no previous digest recorded in $previous_file"
else
    digest="$2"
    valid_digest "$digest" || die "the digest must be sha256: followed by 64 lowercase hex characters"
fi

lock="$STATE_DIR/$KAIRO_ENV.lock"
exec 9>"$lock"
flock -n 9 || die "another deploy of $KAIRO_ENV is running"

start_app() {
    API_IMAGE="$API_IMAGE_REPOSITORY@$1" compose up -d --wait --no-deps api worker beat
    API_IMAGE="$API_IMAGE_REPOSITORY@$1" compose up -d --no-deps proxy
    compose exec -T proxy nginx -t
    compose exec -T proxy nginx -s reload
}

restore_previous() {
    if valid_digest "$current" && [[ "$current" != "$digest" ]]; then
        log "starting the previous digest $current again"
        if start_app "$current" && health_check; then
            log "previous digest restored; the new one was not recorded"
        else
            log "the previous digest did not come back healthy either: manual action needed"
        fi
    fi
    alert "[$APP_NAME $KAIRO_ENV] deploy failed" "Deploy of $digest failed on $KAIRO_ENV. See the deploy log on the VPS."
}

trap 'log "deploy failed before the new image started"; alert "[$APP_NAME $KAIRO_ENV] deploy failed" "Deploy of $digest failed on $KAIRO_ENV before the new image started. The running version is unchanged."' ERR

export API_IMAGE="$API_IMAGE_REPOSITORY@$digest"
front_digest="$(cat "$STATE_DIR/$KAIRO_ENV.front.digest" 2>/dev/null || true)"
if valid_digest "$front_digest" && [[ -n "${FRONT_IMAGE_REPOSITORY:-}" ]]; then
    export FRONT_IMAGE="$FRONT_IMAGE_REPOSITORY@$front_digest"
fi
log "deploying $digest$($rollback && echo ' (rollback)')"

compose pull api
ensure_edge_network
ensure_internal_network
compose up -d --wait db redis

if [[ "${KAIRO_SKIP_BACKUP:-0}" != "1" ]]; then
    "$(dirname "${BASH_SOURCE[0]}")/backup-db.sh" "$KAIRO_ENV" --label pre-deploy
fi

compose run --rm migrate

trap 'log "deploy failed"; restore_previous' ERR
start_app "$digest"
health_check || false
trap - ERR

if [[ "$current" != "$digest" ]]; then
    [[ -n "$current" ]] && printf '%s\n' "$current" >"$previous_file"
    printf '%s\n' "$digest" >"$current_file"
fi
log "deployed $digest"
