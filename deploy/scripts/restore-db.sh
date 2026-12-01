#!/usr/bin/env bash
# Restore an encrypted backup into an environment (vps-hostinger.md, Restore).
#
#   deploy/scripts/restore-db.sh <stg|prod> <file.dump.age> --identity <age identity file> [--replace]
#
# Stops api, worker and beat, restores into an empty database (or, with
# --replace, drops and recreates it first), prints the row counts of users,
# habits and logs, then starts api, checks health and starts worker and beat.
# The age identity is the private key kept off the VPS; pass its path for the
# duration of the restore only. Production asks for the project name typed
# back unless KAIRO_CONFIRM matches it.
set -Eeuo pipefail

# shellcheck source=lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

usage() {
    echo "usage: $0 <stg|prod> <file.dump.age> --identity <file> [--replace]" >&2
    exit 2
}

[[ $# -ge 4 ]] || usage
load_env "$1"
backup="$2"
shift 2
identity=""
replace=false
while [[ $# -gt 0 ]]; do
    case "$1" in
        --identity) identity="${2:-}"; shift 2 ;;
        --replace) replace=true; shift ;;
        *) usage ;;
    esac
done
require POSTGRES_DB POSTGRES_USER APP_DOMAIN API_IMAGE_REPOSITORY
[[ -f "$backup" ]] || die "backup file not found: $backup"
[[ -f "$identity" ]] || die "age identity file not found"
if [[ -f "$backup.sha256" ]]; then
    (cd "$(dirname "$backup")" && sha256sum --check --quiet -- "$(basename "$backup").sha256") \
        || die "checksum mismatch for $backup"
fi

digest="$(cat "$STATE_DIR/$KAIRO_ENV.digest" 2>/dev/null || true)"
valid_digest "$digest" || die "no deployed digest recorded for $KAIRO_ENV; deploy first"
export API_IMAGE="$API_IMAGE_REPOSITORY@$digest"

if [[ "$KAIRO_ENV" == "prod" ]]; then
    if [[ "${KAIRO_CONFIRM:-}" != "$COMPOSE_PROJECT" ]]; then
        [[ -t 0 ]] || die "set KAIRO_CONFIRM=$COMPOSE_PROJECT to restore production non-interactively"
        read -r -p "Restoring into $COMPOSE_PROJECT. Type the project name to continue: " typed
        [[ "$typed" == "$COMPOSE_PROJECT" ]] || die "confirmation did not match"
    fi
fi

compose up -d --wait db

# Prove the identity and the archive before anything is stopped or dropped:
# decrypt to pg_restore --list, streaming, nothing written to disk.
log "checking $(basename "$backup")"
age --decrypt --identity "$identity" -- "$backup" \
    | compose exec -T db pg_restore --list >/dev/null \
    || die "the backup cannot be decrypted with this identity or is not a pg_dump archive"

psql_db() {
    compose exec -T db psql --quiet --username "$POSTGRES_USER" --no-psqlrc --tuples-only --no-align \
        --set ON_ERROR_STOP=1 "$@"
}

log "stopping api, worker and beat"
compose stop api worker beat

tables="$(psql_db --dbname "$POSTGRES_DB" -c \
    "select count(*) from information_schema.tables where table_schema = 'public'")"
if [[ "${tables//[[:space:]]/}" != "0" ]]; then
    $replace || die "database $POSTGRES_DB is not empty ($tables tables); pass --replace to drop it"
    log "dropping and recreating $POSTGRES_DB"
    psql_db --dbname postgres -v db="$POSTGRES_DB" -v owner="$POSTGRES_USER" <<'SQL'
select pg_terminate_backend(pid) from pg_stat_activity where datname = :'db' and pid <> pg_backend_pid();
drop database :"db";
create database :"db" owner :"owner";
SQL
fi

log "restoring $(basename "$backup")"
age --decrypt --identity "$identity" -- "$backup" \
    | compose exec -T db pg_restore --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
        --no-owner --no-privileges --exit-on-error

for table in accounts_user habits_habit tracking_habitlog; do
    count="$(psql_db --dbname "$POSTGRES_DB" -c "select count(*) from $table")"
    log "rows in $table: ${count//[[:space:]]/}"
done

log "starting api"
compose up -d --wait --no-deps api
compose up -d --no-deps proxy
health_check || die "the api is not healthy after the restore; worker and beat left stopped"
compose up -d --wait --no-deps worker beat
log "restore done; if CALENDAR_TOKEN_KEYS lacks the key the dump expects, calendar connections ask to reconnect"
