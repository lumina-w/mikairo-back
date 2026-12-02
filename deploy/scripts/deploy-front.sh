#!/usr/bin/env bash
# Deploy one frontend image digest to an environment (TerraCore GHCR pattern).
#
#   deploy/scripts/deploy-front.sh <stg|prod> sha256:<64 hex>
#   deploy/scripts/deploy-front.sh <stg|prod> --rollback
#
# Steps: pull the frontend image by digest, recreate `front`, test and reload
# `proxy` so Nginx resolves the new `front` container address, and check that
# `front` answers /index.html. On failure, the previous digest is restored.
set -Eeuo pipefail

# shellcheck source=lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

usage() {
    echo "usage: $0 <stg|prod> <sha256:digest | --rollback>" >&2
    exit 2
}

[[ $# -eq 2 ]] || usage
load_env "$1"
require FRONT_IMAGE_REPOSITORY APP_DOMAIN ADMIN_URL_PATH POSTGRES_DB POSTGRES_USER POSTGRES_PASSWORD

mkdir -p "$STATE_DIR"
current_file="$STATE_DIR/$KAIRO_ENV.front.digest"
previous_file="$STATE_DIR/$KAIRO_ENV.front.previous"
current="$(cat "$current_file" 2>/dev/null || true)"

rollback=false
if [[ "$2" == "--rollback" ]]; then
    rollback=true
    digest="$(cat "$previous_file" 2>/dev/null || true)"
    valid_digest "$digest" || die "no previous frontend digest recorded in $previous_file"
else
    digest="$2"
    valid_digest "$digest" || die "the digest must be sha256: followed by 64 lowercase hex characters"
fi

lock="$STATE_DIR/$KAIRO_ENV.front.lock"
exec 9>"$lock"
flock -n 9 || die "another frontend deploy of $KAIRO_ENV is running"

# Keep API_IMAGE defined for compose config interpolation (deploy/compose.yml).
api_digest="$(cat "$STATE_DIR/$KAIRO_ENV.digest" 2>/dev/null || true)"
if valid_digest "$api_digest" && [[ -n "${API_IMAGE_REPOSITORY:-}" ]]; then
    export API_IMAGE="$API_IMAGE_REPOSITORY@$api_digest"
elif [[ -z "${API_IMAGE:-}" ]]; then
    export API_IMAGE="${API_IMAGE_REPOSITORY:-ghcr.io/invalid/mikairo-back}@sha256:0000000000000000000000000000000000000000000000000000000000000000"
fi

front_health_check() {
    local attempt
    for attempt in 1 2 3 4 5 6 7 8 9 10; do
        if compose exec -T proxy wget -q -O /dev/null "http://front:80/index.html"; then
            log "frontend health check passed (attempt $attempt)"
            return 0
        fi
        sleep "${KAIRO_HEALTH_INTERVAL:-3}"
    done
    return 1
}

start_front() {
    FRONT_IMAGE="$FRONT_IMAGE_REPOSITORY@$1" compose up -d --no-deps front
    FRONT_IMAGE="$FRONT_IMAGE_REPOSITORY@$1" compose exec -T proxy nginx -t
    FRONT_IMAGE="$FRONT_IMAGE_REPOSITORY@$1" compose exec -T proxy nginx -s reload
}

restore_previous() {
    if valid_digest "$current" && [[ "$current" != "$digest" ]]; then
        log "starting the previous frontend digest $current again"
        if FRONT_IMAGE="$FRONT_IMAGE_REPOSITORY@$current" start_front "$current" && FRONT_IMAGE="$FRONT_IMAGE_REPOSITORY@$current" front_health_check; then
            log "previous frontend digest restored; the new one was not recorded"
        else
            log "the previous frontend digest did not come back healthy either: manual action needed"
        fi
    fi
    alert "[$APP_NAME $KAIRO_ENV] frontend deploy failed" "Frontend deploy of $digest failed on $KAIRO_ENV. See the deploy log on the VPS."
}

trap 'log "frontend deploy failed before the new image started"; alert "[$APP_NAME $KAIRO_ENV] frontend deploy failed" "Frontend deploy of $digest failed on $KAIRO_ENV before the new image started. The running version is unchanged."' ERR

export FRONT_IMAGE="$FRONT_IMAGE_REPOSITORY@$digest"
log "deploying frontend $digest$($rollback && echo ' (rollback)')"

compose pull front

trap 'log "frontend deploy failed"; restore_previous' ERR
start_front "$digest"
front_health_check || false
trap - ERR

if [[ "$current" != "$digest" ]]; then
    [[ -n "$current" ]] && printf '%s\n' "$current" >"$previous_file"
    printf '%s\n' "$digest" >"$current_file"
fi
log "deployed frontend $digest"
