#!/usr/bin/env bash
# Shared helpers of the deploy, backup and restore scripts. Sourced, never run.
#
# Every script takes the environment (`stg` or `prod`) as its first argument
# and works on the Compose project `kairo-<env>` defined by deploy/compose.yml
# with the values of deploy/.env.<env>.

DEPLOY_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck disable=SC2034  # read by the scripts that source this file
STATE_DIR="${KAIRO_STATE_DIR:-$DEPLOY_DIR/state}"

log() {
    printf '%s kairo-%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "${KAIRO_ENV:-?}" "$*" >&2
}

die() {
    log "error: $*"
    exit 1
}

# load_env <env>: validate the name, check the env file and export its values.
load_env() {
    case "${1:-}" in
        stg | prod) KAIRO_ENV="$1" ;;
        *) die "first argument must be stg or prod" ;;
    esac
    export KAIRO_ENV
    ENV_FILE="$DEPLOY_DIR/.env.$KAIRO_ENV"
    [[ -f "$ENV_FILE" ]] || die "missing $ENV_FILE (copy deploy/env.example)"
    local mode
    mode="$(stat -c '%a' "$ENV_FILE")"
    [[ "$mode" =~ ^[0-7]00$ ]] || die "$ENV_FILE must not be readable by group or others (chmod 600)"
    read_env_file "$ENV_FILE"
    COMPOSE_PROJECT="kairo-$KAIRO_ENV"
}

# read_env_file <file>: export KEY=value lines literally, the way Compose reads
# them. The file is never executed by the shell; one pair of surrounding quotes
# is removed.
read_env_file() {
    local line key value
    while IFS= read -r line || [[ -n "$line" ]]; do
        [[ "$line" =~ ^[[:space:]]*(#|$) ]] && continue
        [[ "$line" =~ ^([A-Za-z_][A-Za-z0-9_]*)=(.*)$ ]] || die "unreadable line in $1: ${line%%=*}"
        key="${BASH_REMATCH[1]}"
        value="${BASH_REMATCH[2]}"
        if [[ "$value" =~ ^\"(.*)\"$ || "$value" =~ ^\'(.*)\'$ ]]; then
            value="${BASH_REMATCH[1]}"
        fi
        export "$key=$value"
    done <"$1"
}

# compose <args>: docker compose on this environment's project.
compose() {
    docker compose --project-name "$COMPOSE_PROJECT" --project-directory "$DEPLOY_DIR" \
        --env-file "$ENV_FILE" -f "$DEPLOY_DIR/compose.yml" "$@"
}

require() {
    local name
    for name in "$@"; do
        [[ -n "${!name:-}" ]] || die "$name is not set in $ENV_FILE"
    done
}

valid_digest() {
    [[ "${1:-}" =~ ^sha256:[0-9a-f]{64}$ ]]
}

# health_check: the api answers through the Compose network, with the public
# Host header so ALLOWED_HOSTS is exercised too.
health_check() {
    local attempt
    for attempt in 1 2 3 4 5 6 7 8 9 10; do
        if compose exec -T proxy wget -q -O /dev/null \
            --header "Host: $APP_DOMAIN" --header "X-Forwarded-Proto: https" \
            "http://api:8000/api/v1/health"; then
            log "health check passed (attempt $attempt)"
            return 0
        fi
        sleep "${KAIRO_HEALTH_INTERVAL:-3}"
    done
    return 1
}

# alert <subject> <text>: email the operator through the Brevo API. Never fails
# the caller; a missing configuration is logged.
alert() {
    local subject="$1" text="$2"
    if [[ -z "${BREVO_API_KEY:-}" || -z "${BACKUP_ALERT_EMAIL:-}" || -z "${EMAIL_FROM_ADDRESS:-}" ]]; then
        log "alert not sent (BREVO_API_KEY, BACKUP_ALERT_EMAIL or EMAIL_FROM_ADDRESS missing): $subject"
        return 0
    fi
    local body
    body="$(python3 -c 'import json, sys; print(json.dumps({"sender": {"email": sys.argv[1]}, "to": [{"email": sys.argv[2]}], "subject": sys.argv[3], "textContent": sys.argv[4]}))' \
        "$EMAIL_FROM_ADDRESS" "$BACKUP_ALERT_EMAIL" "$subject" "$text")"
    if ! curl -fsS --max-time 20 -o /dev/null -X POST "${BREVO_API_URL:-https://api.brevo.com/v3/smtp/email}" \
        -H "api-key: $BREVO_API_KEY" -H "content-type: application/json" --data "$body"; then
        log "alert could not be sent: $subject"
    fi
    return 0
}
