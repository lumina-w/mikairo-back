#!/usr/bin/env bash
# Tests of the deploy scripts without a Docker daemon and without any remote.
#
#   PGHOST=127.0.0.1 PGPORT=5432 PGUSER=<role with CREATEDB> PGPASSWORD=... deploy/tests/run.sh
#
# The pg_dump and pg_restore used must match the server's major version, as
# they do on the VPS. When the local ones are newer, set FAKE_PG_IMAGE to the
# server image (postgres:16) and they run from it through the real docker.
#
# `docker` is replaced by tests/fake-docker, which runs the database commands
# against the local PostgreSQL, so pg_dump, age, pg_restore and the checks are
# real. A throwaway database `kairo_deploy_test` is created and dropped.
set -Eeuo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
deploy="$(cd "$here/.." && pwd)"
scripts="$deploy/scripts"
: "${PGHOST:?}" "${PGPORT:?}" "${PGUSER:?}" "${PGPASSWORD:?}"
export PGHOST PGPORT PGUSER PGPASSWORD

work="$(mktemp -d)"
db="kairo_deploy_test"
cleanup() {
    psql -d postgres -qc "drop database if exists $db" >/dev/null 2>&1 || true
    rm -rf -- "$work"
    rm -f -- "$deploy/.env.stg"
}
trap cleanup EXIT

passed=0
failed=0
check() {
    local name="$1"
    shift
    if "$@"; then
        passed=$((passed + 1))
        echo "ok   $name"
    else
        failed=$((failed + 1))
        echo "FAIL $name"
    fi
}

# Fake docker on PATH, state and backups in the work directory.
mkdir -p "$work/bin" "$work/state" "$work/backups"
FAKE_REAL_DOCKER="$(command -v docker || true)"
export FAKE_REAL_DOCKER
if [[ -n "${FAKE_PG_IMAGE:-}" && -z "$FAKE_REAL_DOCKER" ]]; then
    echo "FAKE_PG_IMAGE needs a docker CLI and daemon" >&2
    exit 1
fi
cp "$here/fake-docker" "$work/bin/docker"
chmod +x "$work/bin/docker"
export PATH="$work/bin:$PATH"
export FAKE_DOCKER_LOG="$work/docker.log"
export KAIRO_STATE_DIR="$work/state"
export KAIRO_HEALTH_INTERVAL=0
touch "$FAKE_DOCKER_LOG"

age-keygen -o "$work/identity.txt" 2>/dev/null
recipient="$(age-keygen -y "$work/identity.txt")"

[[ -e "$deploy/.env.stg" ]] && { echo "deploy/.env.stg exists; refusing to overwrite it" >&2; exit 1; }
umask 077
cat >"$deploy/.env.stg" <<EOF
APP_NAME=Mikairo
APP_DOMAIN=app.example.test
ADMIN_URL_PATH=ops/
API_IMAGE_REPOSITORY=registry.example.test/mikairo-back
FRONT_IMAGE_REPOSITORY=registry.example.test/mikairo-front
POSTGRES_DB=$db
POSTGRES_USER=$PGUSER
POSTGRES_PASSWORD="not used by the fake"
BACKUP_AGE_RECIPIENT=$recipient
BACKUP_DIR=$work/backups
BACKUP_RETENTION_DAYS=30
EOF
umask 022

psql -d postgres -qc "drop database if exists $db" -c "create database $db"
psql -d "$db" -q <<'SQL'
create table accounts_user (id int primary key, email text);
create table habits_habit (id int primary key, title text);
create table tracking_habitlog (id int primary key, value numeric);
insert into accounts_user values (1, 'a@example.test'), (2, 'b@example.test');
insert into habits_habit values (1, 'Water');
insert into tracking_habitlog select g, g from generate_series(1, 5) g;
SQL

d1="sha256:$(printf '1%.0s' {1..64})"
d2="sha256:$(printf '2%.0s' {1..64})"

# --- env file guards
check "rejects an unknown environment" bash -c "! '$scripts/deploy.sh' qa '$d1' 2>/dev/null"
chmod 644 "$deploy/.env.stg"
check "rejects a readable env file" bash -c "! '$scripts/deploy.sh' stg '$d1' 2>/dev/null"
chmod 600 "$deploy/.env.stg"
check "rejects a malformed digest" bash -c "! '$scripts/deploy.sh' stg sha256:abc 2>/dev/null"

# --- backup
check "backup succeeds" "$scripts/backup-db.sh" stg --label test
backup="$(find "$work/backups/stg" -name 'kairo-stg-*-test.dump.age' | head -1)"
check "backup file is age encrypted" bash -c "head -c 21 '$backup' | grep -q '^age-encryption.org/v1'"
check "backup has a checksum" bash -c "cd '$(dirname "$backup")' && sha256sum --check --quiet '$(basename "$backup").sha256'"
check "backup is not readable by others" bash -c "[[ \$(stat -c %a '$backup') == 600 ]]"
check "backup content is not plain text" bash -c "! grep -aq 'a@example.test' '$backup'"
check "backup rejects a bad label" bash -c "! '$scripts/backup-db.sh' stg --label 'Bad Label' 2>/dev/null"

# --- deploy
check "first deploy succeeds" "$scripts/deploy.sh" stg "$d1"
check "digest recorded" grep -qx "$d1" "$work/state/stg.digest"
check "pre-deploy backup taken" bash -c "ls '$work/backups/stg' | grep -q 'pre-deploy.dump.age$'"
check "migrations ran" grep -q " run --rm migrate$" "$FAKE_DOCKER_LOG"
check "second deploy succeeds" "$scripts/deploy.sh" stg "$d2"
check "previous digest kept" grep -qx "$d1" "$work/state/stg.previous"

d3="sha256:$(printf '3%.0s' {1..64})"
check "failing health rolls back" bash -c "! FAKE_FAIL_HEALTH=1 FAKE_FAIL_DIGEST='${d3#sha256:}' KAIRO_SKIP_BACKUP=1 '$scripts/deploy.sh' stg '$d3' 2>/dev/null"
check "failed digest not recorded" grep -qx "$d2" "$work/state/stg.digest"
check "previous image started again" bash -c "tail -n 20 '$FAKE_DOCKER_LOG' | grep -q '^up-app .*@$d2$'"
check "failing migration stops the deploy" bash -c "! FAKE_FAIL_MIGRATE=1 KAIRO_SKIP_BACKUP=1 '$scripts/deploy.sh' stg '$d3' 2>/dev/null"
check "explicit rollback goes to the previous digest" env KAIRO_SKIP_BACKUP=1 "$scripts/deploy.sh" stg --rollback
check "rollback recorded" grep -qx "$d1" "$work/state/stg.digest"

# --- frontend deploy
check "first frontend deploy succeeds" "$scripts/deploy-front.sh" stg "$d1"
check "frontend digest recorded" grep -qx "$d1" "$work/state/stg.front.digest"
check "second frontend deploy succeeds" "$scripts/deploy-front.sh" stg "$d2"
check "previous frontend digest kept" grep -qx "$d1" "$work/state/stg.front.previous"
check "failing frontend health rolls back" bash -c "! FAKE_FAIL_FRONT_HEALTH=1 FAKE_FAIL_DIGEST='${d3#sha256:}' '$scripts/deploy-front.sh' stg '$d3' 2>/dev/null"
check "failed frontend digest not recorded" grep -qx "$d2" "$work/state/stg.front.digest"
check "previous frontend image started again" bash -c "tail -n 20 '$FAKE_DOCKER_LOG' | grep -q '^up-front .*@$d2$'"
check "explicit frontend rollback goes to the previous digest" "$scripts/deploy-front.sh" stg --rollback
check "frontend rollback recorded" grep -qx "$d1" "$work/state/stg.front.digest"

# --- restore
check "restore refuses a non-empty database" bash -c "! '$scripts/restore-db.sh' stg '$backup' --identity '$work/identity.txt' 2>/dev/null"
psql -d "$db" -qc "delete from tracking_habitlog" -c "insert into habits_habit values (2, 'changed')"
check "restore with --replace succeeds" "$scripts/restore-db.sh" stg "$backup" --identity "$work/identity.txt" --replace
check "restored logs" bash -c "[[ \$(psql -d '$db' -Atc 'select count(*) from tracking_habitlog') == 5 ]]"
check "restored habits" bash -c "[[ \$(psql -d '$db' -Atc 'select count(*) from habits_habit') == 1 ]]"
age-keygen -o "$work/other.txt" 2>/dev/null
check "restore with the wrong identity fails" bash -c "! '$scripts/restore-db.sh' stg '$backup' --identity '$work/other.txt' --replace 2>/dev/null"
check "a failed decryption leaves the data in place" bash -c "[[ \$(psql -d '$db' -Atc 'select count(*) from tracking_habitlog') == 5 ]]"
printf 'x' >>"$backup"
check "restore rejects a corrupted file" bash -c "! '$scripts/restore-db.sh' stg '$backup' --identity '$work/identity.txt' --replace 2>/dev/null"

# --- daily status
printf 'MemTotal: 4000000 kB\nMemAvailable: 2000000 kB\n' >"$work/meminfo"
export STATUS_MEMINFO="$work/meminfo" STATUS_DOCKER_ROOT="$work"
check "status is OK with a fresh backup and healthy services" "$scripts/status-report.sh" stg --print
check "status names the deployed digest" bash -c "'$scripts/status-report.sh' stg --print | grep -q 'deployed digest: $d1'"
check "status flags an unhealthy service" bash -c "! FAKE_PS='api running unhealthy\n' '$scripts/status-report.sh' stg --print >'$work/status.txt'; grep -q 'service api is running (unhealthy)' '$work/status.txt' && grep -q 'service worker is not created' '$work/status.txt'"
printf 'MemAvailable: 100000 kB\n' >"$work/meminfo"
check "status flags low memory" bash -c "! '$scripts/status-report.sh' stg --print | grep -q '^Status.*OK$'"
printf 'MemAvailable: 2000000 kB\n' >"$work/meminfo"
find "$work/backups/stg" -name '*.dump.age' -exec touch -d '30 hours ago' {} +
check "status flags an old backup" bash -c "'$scripts/status-report.sh' stg --print | grep -q 'last backup is 30 hours old'"

# --- Cloudflare ranges (documentation networks, never real ones)
export KAIRO_REAL_IP_DIR="$work/real-ip"
cf="$KAIRO_REAL_IP_DIR/cloudflare.conf"
printf '192.0.2.0/24\n198.51.100.0/24\n' >"$work/cf-v4"
printf '2001:db8::/32\n' >"$work/cf-v6"
export KAIRO_CF_IPS_V4_URL="file://$work/cf-v4" KAIRO_CF_IPS_V6_URL="file://$work/cf-v6"
check "ranges refresh succeeds" "$scripts/cloudflare-ips.sh" stg
check "ranges file trusts only the listed networks" bash -c "[[ \$(grep -c '^set_real_ip_from' '$cf') == 3 ]] && grep -qx 'set_real_ip_from 2001:db8::/32;' '$cf'"
check "ranges file reads CF-Connecting-IP" grep -qx 'real_ip_header CF-Connecting-IP;' "$cf"
check "proxy reloaded after a change" bash -c "tail -n 3 '$FAKE_DOCKER_LOG' | grep -q 'exec -T proxy nginx -s reload'"
cp "$cf" "$work/cf-good"
printf '192.0.2.0/24\nnot-a-network\n' >"$work/cf-v4"
check "invalid list is refused" bash -c "! '$scripts/cloudflare-ips.sh' stg 2>/dev/null"
check "invalid list keeps the previous file" cmp -s "$cf" "$work/cf-good"
printf '2001:db8::/32\n' >"$work/cf-v4"
check "a network of the wrong family is refused" bash -c "! '$scripts/cloudflare-ips.sh' stg 2>/dev/null"
: >"$work/cf-v4"
check "an empty list is refused" bash -c "! '$scripts/cloudflare-ips.sh' stg 2>/dev/null"
export KAIRO_CF_IPS_V4_URL="file://$work/missing"
check "a failed download is refused" bash -c "! '$scripts/cloudflare-ips.sh' stg 2>/dev/null"
check "a failed download keeps the previous file" cmp -s "$cf" "$work/cf-good"
printf '203.0.113.0/24\n' >"$work/cf-v4"
export KAIRO_CF_IPS_V4_URL="file://$work/cf-v4"
check "nginx rejecting the new file restores the previous one" bash -c "! FAKE_FAIL_NGINX_TEST=1 '$scripts/cloudflare-ips.sh' stg 2>/dev/null && cmp -s '$cf' '$work/cf-good'"

echo "$passed passed, $failed failed"
[[ "$failed" -eq 0 ]]
