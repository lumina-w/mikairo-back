# Deployment runbook

Last updated: 10-11-2026

How the API stack is deployed, backed up and restored on the Hostinger VPS.
The plan and its decisions are in
[`kairo-docs/docs/deployment/vps-hostinger.md`](https://github.com/lumina-w/kairo-docs/blob/dev/docs/deployment/vps-hostinger.md)
(SR-23 to SR-25 in `kairo-docs/docs/security/security-requirements.md`);
this file is the operator view of what `deploy/` implements. No hostname, IP
or account identifier appears here on purpose.

## Layout

```
deploy/
  compose.yml            # proxy, api, worker, beat, db, redis; migrate and certbot as one-off tools
  env.example            # template of deploy/.env.<env> on the VPS (never committed)
  nginx/
    common.conf          # security headers (SR-9) and proxy headers, included by every location
    templates/           # 00-http (ACME, redirect), 10-https (TLS, rate limits, body sizes, admin allowlist, PWA)
    entrypoint/          # 40-kairo-tls-guard.sh: HTTP only until the certificate exists
  scripts/
    lib.sh               # env loading (never executed by the shell), compose wrapper, health check, alerts
    deploy.sh            # deploy a digest, automatic and explicit rollback
    backup-db.sh         # encrypted dump, off-VPS copy, retention, failure alert
    restore-db.sh        # restore into an empty or replaced database, row counts, ordered start
    certificate.sh       # issue and renew the Let's Encrypt certificate
    install-cron.sh      # daily backup and certificate renewal in the operator's crontab
  tests/                 # run.sh and fake-docker: the scripts against a local PostgreSQL
```

One Compose project per environment, `kairo-stg` and `kairo-prod`, from the
same files: the first argument of every script is `stg` or `prod`, and the
values come from `deploy/.env.stg` or `deploy/.env.prod` (mode 600, refused
otherwise). Variables: `docs/environment.md`, "Deployment, proxy and backups".

## Rules

- The VPS never builds application images. `api`, `worker`, `beat` and
  `migrate` run `API_IMAGE_REPOSITORY@sha256:...`; a tag is refused.
- `db` and `redis` publish no port; only the proxy does (SR-23).
- App containers run as the image's non-root user with a read-only root
  filesystem and `no-new-privileges`; no container mounts the Docker socket
  (SR-24).
- The Django admin answers only from the VPS and private networks: reach it
  through an SSH tunnel.
- Never run these scripts against an environment from a laptop or from CI by
  hand; they run on the VPS, by the operator or by the CD job.

## First setup of an environment

1. Clone the repository on the VPS and check out the branch of the
   environment (`stg` or `main`).
2. `install -m 600 deploy/env.example deploy/.env.<env>` and fill it.
3. Generate the backup key pair off the VPS (`age-keygen -o kairo-backup.key`)
   and put only the public key (`age1...`) in `BACKUP_AGE_RECIPIENT`. Keep
   the identity file in the operator's password manager.
4. Configure the rclone remote named in `BACKUP_REMOTE` (`rclone config`);
   production refuses to back up without it.
5. Install `age`, `rclone`, `curl`, `python3` and `flock` on the VPS (Docker
   with the Compose plugin is already there).
6. `docker login` to the registry with a read-only package token.
7. First deploy: `deploy/scripts/deploy.sh <env> sha256:<digest>`. The proxy
   starts with HTTP only.
8. `deploy/scripts/certificate.sh <env> issue`, then the proxy restarts with
   HTTPS.
9. `deploy/scripts/install-cron.sh <env>`.

## Deploy

```bash
deploy/scripts/deploy.sh prod sha256:<digest>
```

1. Validates the environment, the env file permissions and the digest; takes
   a lock so two deploys of one environment never overlap.
2. Pulls the image by digest; starts `db` and `redis`.
3. Takes an encrypted `pre-deploy` backup.
4. Runs `manage.py migrate` in a one-off container.
5. Starts `api`, `worker` and `beat` on the new image (waits for their
   health checks), starts the proxy, `nginx -t`, reload.
6. Health check: `GET /api/v1/health` from the proxy container with the
   public `Host` header.
7. Records the digest in `deploy/state/<env>.digest` and the one before in
   `<env>.previous`.

If step 5 or 6 fails, the previous digest is started again and an alert is
emailed; the new digest is not recorded. A failure before step 5 changes
nothing that runs and also alerts. Migrations stay backward compatible for
one release (expand, then contract), so the previous image works on the
migrated schema.

Rollback by hand: `deploy/scripts/deploy.sh prod --rollback` deploys the
digest in `<env>.previous`.

## Backups

- `deploy/scripts/backup-db.sh <env> [--label <name>]`, daily from cron at
  08:30 UTC for production and 09:00 UTC for staging (03:30 and 04:00 in
  Colombia).
- `pg_dump` in custom format inside the `db` container, piped straight into
  `age` (the plain dump never touches the disk), checked (age header, size),
  written with mode 600 under `BACKUP_DIR/<env>/` with a `.sha256` file.
- Copied with rclone to `BACKUP_REMOTE/<env>/` and verified with
  `rclone check`; local and remote files older than `BACKUP_RETENTION_DAYS`
  (30) are deleted.
- Any failure emails `BACKUP_ALERT_EMAIL` through the Brevo API and exits 1;
  the cron log is `BACKUP_DIR/logs/backup-<env>.log`.
- Export archives are not backed up: they are regenerable and expire in 72
  hours.

## Restore

```bash
deploy/scripts/restore-db.sh stg /path/kairo-stg-<stamp>.dump.age --identity /path/kairo-backup.key
```

1. Verifies the `.sha256` file when present, then decrypts the archive into
   `pg_restore --list` (streaming, nothing on disk) to prove the identity and
   the archive before anything is stopped.
2. Production asks for the project name typed back (or `KAIRO_CONFIRM=kairo-prod`).
3. Stops `api`, `worker` and `beat`. Refuses a database that has tables
   unless `--replace` is passed, which drops and recreates it.
4. Restores with `pg_restore --exit-on-error` and prints the row counts of
   users, habits and logs.
5. Starts `api`, runs the health check, then starts `worker` and `beat`.

`CALENDAR_TOKEN_KEYS` must contain the key the dump's tokens were encrypted
with; otherwise calendar connections ask the users to reconnect (no data is
lost). Rehearse the restore on staging every quarter and record the date in
the checkpoint (SR-25).

## Certificates

`deploy/scripts/certificate.sh <env> issue` once, `renew` daily from cron at
04:17 UTC (it reloads nginx). Until a certificate exists the proxy serves port
80 only (ACME challenge and redirect).

## Testing the scripts

```bash
PGHOST=127.0.0.1 PGPORT=5432 PGUSER=<role with CREATEDB> PGPASSWORD=<password> deploy/tests/run.sh
```

`deploy/tests/fake-docker` replaces `docker`: database commands run against
the local PostgreSQL, so dump, encryption, checksum and restore are real;
deploy steps are recorded and failures injected. The client tools must be of
the server's major version (on the VPS they run inside the `db` container);
when the local ones are newer, `FAKE_PG_IMAGE=postgres:16` takes them from
the server image. CI runs it in the `deploy-scripts` job with shellcheck and
`docker compose config`.

## Not covered yet

- The CD workflows that publish the image and call `deploy.sh` over SSH or a
  self-hosted runner.
- How staging is exposed on the shared VPS (own ports behind the DNS provider
  or a shared edge proxy); `PROXY_HTTP_PORT` and `PROXY_HTTPS_PORT` allow
  either.
- The daily disk, memory and backup status email and the external uptime
  monitor of the deployment plan.
