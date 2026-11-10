#!/usr/bin/env bash
# Daily status of one environment (vps-hostinger.md, Monitoring): disk,
# memory, the state of every service, the age of the last backup and the
# deployed digest, emailed to BACKUP_ALERT_EMAIL through the Brevo API.
#
#   deploy/scripts/status-report.sh <stg|prod> [--print]
#
# The subject says OK or ATTENTION; ATTENTION when the disk is above
# STATUS_DISK_LIMIT percent (default 85), memory available is below
# STATUS_MEMORY_MIN_MB (default 256), a service is not running or not
# healthy, or the newest backup is older than 26 hours. --print writes the
# report to stdout and sends nothing. Exits 1 on ATTENTION.
set -Eeuo pipefail

# shellcheck source=lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

[[ $# -ge 1 ]] || { echo "usage: $0 <stg|prod> [--print]" >&2; exit 2; }
load_env "$1"
print_only=false
[[ "${2:-}" == "--print" ]] && print_only=true
require BACKUP_DIR

disk_limit="${STATUS_DISK_LIMIT:-85}"
memory_min="${STATUS_MEMORY_MIN_MB:-256}"
problems=()
lines=()

# Disk: the filesystem of the backups and the one of the Docker data.
for path in "$BACKUP_DIR" "${STATUS_DOCKER_ROOT:-/var/lib/docker}"; do
    [[ -e "$path" ]] || continue
    used="$(df --output=pcent "$path" | tail -1 | tr -dc '0-9')"
    lines+=("disk $path: ${used}% used")
    if [[ "$used" -gt "$disk_limit" ]]; then
        problems+=("disk $path at ${used}% (limit ${disk_limit}%)")
    fi
done

# Memory available, from /proc/meminfo (STATUS_MEMINFO for tests).
available_kb="$(awk '/^MemAvailable:/ {print $2}' "${STATUS_MEMINFO:-/proc/meminfo}")"
available_mb=$((available_kb / 1024))
lines+=("memory available: ${available_mb} MB")
if [[ "$available_mb" -lt "$memory_min" ]]; then
    problems+=("memory available ${available_mb} MB (minimum ${memory_min} MB)")
fi

# Services: every long-running one must be running, and healthy when it has a check.
declare -A seen=()
while read -r service state health; do
    [[ -n "$service" ]] || continue
    seen[$service]=1
    lines+=("service $service: $state${health:+ ($health)}")
    if [[ "$state" != "running" || ( -n "$health" && "$health" != "healthy" ) ]]; then
        problems+=("service $service is $state${health:+ ($health)}")
    fi
done < <(compose ps --all --format '{{.Service}} {{.State}} {{.Health}}' 2>/dev/null || true)
for service in proxy api worker beat db redis; do
    if [[ -z "${seen[$service]:-}" ]]; then
        lines+=("service $service: missing")
        problems+=("service $service is not created")
    fi
done

# Newest backup.
newest="$(find "$BACKUP_DIR/$KAIRO_ENV" -maxdepth 1 -type f -name "kairo-$KAIRO_ENV-*.dump.age" \
    -printf '%T@ %f\n' 2>/dev/null | sort -n | tail -1 || true)"
if [[ -z "$newest" ]]; then
    lines+=("last backup: none")
    problems+=("no backup found in $BACKUP_DIR/$KAIRO_ENV")
else
    stamp="${newest%% *}"
    age_hours=$(( ($(date +%s) - ${stamp%.*}) / 3600 ))
    lines+=("last backup: ${newest#* } (${age_hours} h ago)")
    if [[ "$age_hours" -ge 26 ]]; then
        problems+=("last backup is ${age_hours} hours old")
    fi
fi

digest="$(cat "$STATE_DIR/$KAIRO_ENV.digest" 2>/dev/null || echo none)"
lines+=("deployed digest: $digest")

status="OK"
[[ ${#problems[@]} -eq 0 ]] || status="ATTENTION"
report="$(
    echo "Status of $COMPOSE_PROJECT at $(date -u +%Y-%m-%dT%H:%M:%SZ): $status"
    if [[ ${#problems[@]} -gt 0 ]]; then
        echo
        echo "Needs attention:"
        printf -- '- %s\n' "${problems[@]}"
    fi
    echo
    printf -- '- %s\n' "${lines[@]}"
)"

if $print_only; then
    printf '%s\n' "$report"
else
    alert "[${APP_NAME:-app} $KAIRO_ENV] daily status: $status" "$report"
    log "status $status sent"
fi
[[ "$status" == "OK" ]]
