#!/usr/bin/env bash
# Install (or refresh) the scheduled jobs of one environment in the crontab of
# the user that runs the deployment. Idempotent: the block between the markers
# is replaced, the rest of the crontab is kept.
#
#   deploy/scripts/install-cron.sh <stg|prod>
#
# Times are UTC. The backup runs at 08:30 UTC (03:30 in Colombia); staging
# runs 30 minutes later so the two dumps never overlap.
set -Eeuo pipefail

# shellcheck source=lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

[[ $# -eq 1 ]] || { echo "usage: $0 <stg|prod>" >&2; exit 2; }
load_env "$1"
require BACKUP_DIR

scripts="$DEPLOY_DIR/scripts"
logs="$BACKUP_DIR/logs"
mkdir -p "$logs"
minute=30
[[ "$KAIRO_ENV" == "stg" ]] && minute=0
hour=8
[[ "$KAIRO_ENV" == "stg" ]] && hour=9

begin="# >>> kairo-$KAIRO_ENV (deploy/scripts/install-cron.sh)"
end="# <<< kairo-$KAIRO_ENV"
block="$(cat <<EOF
$begin
CRON_TZ=UTC
$minute $hour * * * $scripts/backup-db.sh $KAIRO_ENV >>$logs/backup-$KAIRO_ENV.log 2>&1
17 4 * * * $scripts/certificate.sh $KAIRO_ENV renew >>$logs/certificate-$KAIRO_ENV.log 2>&1
$end
EOF
)"

existing="$(crontab -l 2>/dev/null || true)"
kept="$(printf '%s\n' "$existing" | awk -v b="$begin" -v e="$end" '
    $0 == b {skip = 1; next}
    $0 == e {skip = 0; next}
    !skip')"
printf '%s\n%s\n' "$kept" "$block" | sed '/./,$!d' | crontab -
log "cron installed: backup at $(printf '%02d:%02d' "$hour" "$minute") UTC, certificate renewal at 04:17 UTC"
