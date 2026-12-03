#!/usr/bin/env bash
# Shared helpers of the deploy, backup and restore scripts. Sourced, never run.
#
# Every script takes the environment (`stg` or `prod`) as its first argument
# and works on the Compose project `kairo-<env>` (or KAIRO_COMPOSE_PROJECT)
# defined by deploy/compose.yml with the values of deploy/.env.<env>.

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
    COMPOSE_PROJECT="${KAIRO_COMPOSE_PROJECT:-kairo-$KAIRO_ENV}"
    [[ "$COMPOSE_PROJECT" =~ ^[a-z0-9][a-z0-9_-]*$ ]] || die "KAIRO_COMPOSE_PROJECT must be a valid Compose project name"
    PROXY_MODE="${PROXY_MODE:-tls}"
    export PROXY_MODE
    case "$PROXY_MODE" in
        tls) ;;
        behind-edge)
            require EDGE_NETWORK EDGE_ALIAS EDGE_SUBNET
            valid_ipv4_cidr "$EDGE_SUBNET" || die "EDGE_SUBNET must be an IPv4 network such as 172.30.30.0/24"
            ;;
        *) die "PROXY_MODE must be tls or behind-edge" ;;
    esac
    if [[ -n "${INTERNAL_NETWORK:-}${INTERNAL_SUBNET:-}${INTERNAL_GATEWAY:-}" ]]; then
        [[ "$PROXY_MODE" == "behind-edge" ]] || die "INTERNAL_NETWORK needs PROXY_MODE=behind-edge"
        require INTERNAL_NETWORK INTERNAL_SUBNET INTERNAL_GATEWAY
        valid_ipv4_cidr "$INTERNAL_SUBNET" || die "INTERNAL_SUBNET must be an IPv4 network such as 172.30.50.0/24"
        valid_ipv4 "$INTERNAL_GATEWAY" || die "INTERNAL_GATEWAY must be an IPv4 address such as 172.30.50.1"
    fi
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
    local files=(-f "$DEPLOY_DIR/compose.yml")
    if [[ "$PROXY_MODE" == "behind-edge" ]]; then
        files+=(-f "$DEPLOY_DIR/compose.edge.yml")
    fi
    if [[ -n "${INTERNAL_NETWORK:-}" ]]; then
        files+=(-f "$DEPLOY_DIR/compose.internal.yml")
    fi
    docker compose --project-name "$COMPOSE_PROJECT" --project-directory "$DEPLOY_DIR" \
        --env-file "$ENV_FILE" "${files[@]}" "$@"
}

# ensure_edge_network: behind-edge mode needs the shared edge's network before
# the proxy starts; create it (unattached) on EDGE_SUBNET when the edge is not
# up yet. The proxy trusts X-Real-IP only from EDGE_SUBNET, so an existing
# network on any other subnet is refused instead of silently breaking the
# visitor address.
ensure_edge_network() {
    [[ "$PROXY_MODE" == "behind-edge" ]] || return 0
    local subnets
    if subnets="$(docker network inspect -f '{{range .IPAM.Config}}{{.Subnet}} {{end}}' "$EDGE_NETWORK" 2>/dev/null)"; then
        [[ " $subnets " == *" $EDGE_SUBNET "* ]] \
            || die "network $EDGE_NETWORK has subnet(s) '${subnets% }', expected $EDGE_SUBNET"
    else
        log "creating the edge network $EDGE_NETWORK ($EDGE_SUBNET)"
        docker network create --driver bridge --subnet "$EDGE_SUBNET" "$EDGE_NETWORK" >/dev/null
    fi
}

# ensure_internal_network: the private network to Lúmina OS (LW-STD-IPI
# ADR-013), created by root on the VPS with its fixed subnet. Refused on any
# other subnet or gateway: the proxy allows /internal/ only from INTERNAL_SUBNET
# and denies INTERNAL_GATEWAY, the host's address on that network.
ensure_internal_network() {
    [[ -n "${INTERNAL_NETWORK:-}" ]] || return 0
    local subnets gateways
    subnets="$(docker network inspect -f '{{range .IPAM.Config}}{{.Subnet}} {{end}}' "$INTERNAL_NETWORK" 2>/dev/null)" \
        || die "network $INTERNAL_NETWORK is missing: root creates it with luminaw-os deploy/scripts/deploy-edge.sh --create-networks"
    [[ " $subnets " == *" $INTERNAL_SUBNET "* ]] \
        || die "network $INTERNAL_NETWORK has subnet(s) '${subnets% }', expected $INTERNAL_SUBNET"
    gateways="$(docker network inspect -f '{{range .IPAM.Config}}{{.Gateway}} {{end}}' "$INTERNAL_NETWORK")"
    [[ " $gateways " == *" $INTERNAL_GATEWAY "* ]] \
        || die "network $INTERNAL_NETWORK has gateway(s) '${gateways% }', expected INTERNAL_GATEWAY=$INTERNAL_GATEWAY"
}

# valid_ipv4 <value>: a.b.c.d with octets 0-255.
valid_ipv4() {
    local IFS=. octet
    [[ "${1:-}" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}$ ]] || return 1
    for octet in $1; do
        (( 10#$octet <= 255 )) || return 1
    done
}

# valid_ipv4_cidr <value>: a.b.c.d/n with octets 0-255 and n 8-30.
valid_ipv4_cidr() {
    local IFS=. octet
    [[ "${1:-}" =~ ^([0-9]{1,3}\.){3}[0-9]{1,3}/([0-9]{1,2})$ ]] || return 1
    (( BASH_REMATCH[2] >= 8 && BASH_REMATCH[2] <= 30 )) || return 1
    for octet in ${1%/*}; do
        (( 10#$octet <= 255 )) || return 1
    done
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
