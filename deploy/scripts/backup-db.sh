#!/usr/bin/env bash
# Encrypted PostgreSQL backup of one environment (SR-25, vps-hostinger.md, Backups).
#
#   deploy/scripts/backup-db.sh <stg|prod> [--label <name>]
#
# pg_dump in custom format inside the db container, encrypted with age to
# BACKUP_AGE_RECIPIENT before it touches the disk, checked, copied off the VPS
# with rclone to BACKUP_REMOTE, and pruned locally and remotely after
# BACKUP_RETENTION_DAYS. Any failure emails BACKUP_ALERT_EMAIL and exits 1.
set -Eeuo pipefail

# shellcheck source=lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"

[[ $# -ge 1 ]] || { echo "usage: $0 <stg|prod> [--label <name>]" >&2; exit 2; }
load_env "$1"
shift
label=""
while [[ $# -gt 0 ]]; do
    case "$1" in
        --label)
            [[ "${2:-}" =~ ^[a-z0-9-]{1,32}$ ]] || die "--label takes lowercase letters, digits and dashes"
            label="-$2"
            shift 2
            ;;
        *) die "unknown option $1" ;;
    esac
done

on_error() {
    log "backup failed"
    [[ -n "${partial:-}" && -f "$partial" ]] && rm -f -- "$partial"
    alert "[${APP_NAME:-app} $KAIRO_ENV] database backup failed" \
        "The backup of $KAIRO_ENV failed at $(date -u +%Y-%m-%dT%H:%M:%SZ). See the backup log on the VPS."
}
trap on_error ERR

require BACKUP_AGE_RECIPIENT BACKUP_DIR POSTGRES_DB POSTGRES_USER
[[ "$BACKUP_AGE_RECIPIENT" =~ ^age1[0-9a-z]{58}$ ]] || die "BACKUP_AGE_RECIPIENT must be an age public key (age1...)"
retention="${BACKUP_RETENTION_DAYS:-30}"
[[ "$retention" =~ ^[0-9]+$ && "$retention" -ge 1 ]] || die "BACKUP_RETENTION_DAYS must be a positive number"
if [[ "$KAIRO_ENV" == "prod" && -z "${BACKUP_REMOTE:-}" ]]; then
    die "BACKUP_REMOTE is required in production: backups must leave the VPS (SR-25)"
fi

umask 077
dir="$BACKUP_DIR/$KAIRO_ENV"
mkdir -p "$dir"
name="kairo-$KAIRO_ENV-$(date -u +%Y%m%dT%H%M%SZ)$label.dump.age"
partial="$dir/.$name.partial"

log "dumping $POSTGRES_DB"
compose exec -T db pg_dump --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
    --format custom --no-owner --no-privileges \
    | age --encrypt --recipient "$BACKUP_AGE_RECIPIENT" --output "$partial"

[[ -s "$partial" ]] || die "the encrypted dump is empty"
head -c 21 "$partial" | grep -q "^age-encryption.org/v1" || die "the file is not an age file"
mv -- "$partial" "$dir/$name"
partial=""
(cd "$dir" && sha256sum -- "$name" >"$name.sha256")
log "wrote $dir/$name ($(stat -c '%s' "$dir/$name") bytes)"

if [[ -n "${BACKUP_REMOTE:-}" ]]; then
    remote="${BACKUP_REMOTE%/}/$KAIRO_ENV"
    rclone copyto -- "$dir/$name" "$remote/$name"
    rclone copyto -- "$dir/$name.sha256" "$remote/$name.sha256"
    rclone check --one-way --include "$name" -- "$dir" "$remote"
    rclone delete --min-age "${retention}d" --include "kairo-$KAIRO_ENV-*" -- "$remote"
    log "copied to $remote"
fi

find "$dir" -maxdepth 1 -type f -name "kairo-$KAIRO_ENV-*" -mtime "+$((retention - 1))" -print -delete \
    | while read -r old; do log "pruned $old"; done
log "backup done"
