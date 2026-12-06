# Deployment runbook

Last updated: 10-11-2026

How the API stack is deployed, backed up and restored on the Hostinger VPS.
The plan and its decisions are in
[`mikairo-docs/docs/deployment/vps-hostinger.md`](https://github.com/lumina-w/mikairo-docs/blob/dev/docs/deployment/vps-hostinger.md)
(SR-23 to SR-25 in `mikairo-docs/docs/security/security-requirements.md`);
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
    entrypoint/          # 40-kairo-proxy-mode.sh: servers of PROXY_MODE; HTTP only until the certificate exists
    real-ip/             # cloudflare.conf, generated on the VPS by cloudflare-ips.sh (ignored by git)
  scripts/
    lib.sh               # env loading (never executed by the shell), compose wrapper, health check, alerts
    deploy.sh            # deploy a backend digest, automatic and explicit rollback
    deploy-front.sh      # deploy a frontend digest, automatic and explicit rollback
    backup-db.sh         # encrypted dump, off-VPS copy, retention, failure alert
    restore-db.sh        # restore into an empty or replaced database, row counts, ordered start
    certificate.sh       # issue and renew the Let's Encrypt certificate
    install-cron.sh      # daily backup, certificate renewal and status email, weekly Cloudflare ranges
    cloudflare-ips.sh    # Cloudflare proxy ranges the proxy trusts for the visitor's address
    status-report.sh     # daily status: disk, memory, services, last backup, deployed digest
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
- The API reference (`/api/v1/docs/`, `/api/v1/redoc/`, `/api/v1/schema/`)
  goes through the public `location /api/` and Django answers it only to an
  `is_staff` session; sign in to the PWA of that environment with a staff
  account first.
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
7. `deploy/scripts/cloudflare-ips.sh <env>`, so the proxy starts with the
   visitor's address (see "Behind Cloudflare").
8. First deploy: `deploy/scripts/deploy.sh <env> sha256:<digest>`. The proxy
   starts with HTTP only.
9. `deploy/scripts/certificate.sh <env> issue`, then the proxy restarts with
   HTTPS.
10. `deploy/scripts/install-cron.sh <env>`.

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

## Staging on the shared VPS

Decided on 10-11-2026: staging publishes its own ports (and, like production,
is proxied by Cloudflare, see "Behind Cloudflare"). In `deploy/.env.stg`
set `PROXY_HTTP_PORT=8080` and `PROXY_HTTPS_PORT=8443`. Cloudflare (the DNS
provider, decided the same day) proxies `STAGING_APP_DOMAIN` and an Origin
Rule sends its HTTP traffic to 8080 and its HTTPS traffic to 8443, so the ACME
HTTP-01 challenge still reaches the staging proxy. For that hostname use
SSL/TLS Full (strict) and keep `/.well-known/acme-challenge/` on HTTP. Open
8080 and 8443 in the VPS firewall only to Cloudflare's published proxy
ranges (SR-23); 80 and 443 stay with production.

## Behind a shared edge proxy

On a VPS where another stack already owns ports 80 and 443, set
`PROXY_MODE=behind-edge` in `deploy/.env.<env>`, with `EDGE_NETWORK` (the
Docker network of the shared edge), `EDGE_ALIAS` (the name the edge uses
to reach this proxy) and `EDGE_SUBNET` (the fixed IPv4 subnet of that
network). `scripts/lib.sh` then adds `compose.edge.yml`: the proxy
publishes no host port and joins `EDGE_NETWORK` as `EDGE_ALIAS`;
`scripts/deploy.sh` creates the network on `EDGE_SUBNET` when it does not
exist yet and refuses one on another subnet. The proxy trusts `X-Real-IP`
only from `EDGE_SUBNET`. On a VPS where the edge's owner creates the edge
networks (the usual case), creating it here is only a fallback: the network
is external to the Compose project, so `down` never removes it, and an
existing network on another subnet aborts the deploy. The proxy
serves the application on port 80 only (`templates/20-edge.conf.template`).

The edge owns the certificate of `APP_DOMAIN` (`scripts/certificate.sh`
refuses to run in this mode) and must, for that hostname:

- proxy to `http://<EDGE_ALIAS>:80` through a variable and `resolver
  127.0.0.11`, so the edge still starts while this stack is down;
- set `Host`, `X-Forwarded-Proto https` and `X-Real-IP` to the visitor
  address (resolving Cloudflare itself). Requests without `X-Real-IP` get a
  400, and the admin allowlist is checked against that address.

### Private network to Lúmina OS (production only)

The internal commercial API is served only between production environments
(LW-STD-IPI 1.1.0, ADR-013). In production behind the shared edge, set
`INTERNAL_NETWORK=luminaw-os-mikairo`, `INTERNAL_SUBNET=172.30.50.0/24` and
`INTERNAL_GATEWAY=172.30.50.1` (root creates that network with the luminaw-os
`deploy-edge.sh --create-networks`; `deploy.sh` refuses a missing one, or one
on another subnet or gateway) and `INTERNAL_COMMERCIAL_EDGE=private-network`. `scripts/lib.sh` adds
`compose.internal.yml`: the proxy joins that network as `EDGE_ALIAS` and serves
`/internal/` on port 8081 (`templates/30-internal.conf.template`) only to
`INTERNAL_SUBNET`, minus `INTERNAL_GATEWAY` (the bridge gateway is the VPS
host, which must not call the API), with `Host` set to `APP_DOMAIN` and the
`X-Kairo-Internal-Hop` header Django requires in that mode. Lúmina OS uses the
base URL `http://<EDGE_ALIAS>:8081/internal/commercial/v1`. The shared edge
answers `404` to `/internal/` on the public hostname, and the public
`location /internal/` clears the hop header, so the namespace is unreachable
from the internet. No Cloudflare Access is needed.

`docker compose exec api python manage.py internal_api_report --hours 24`
prints the internal API's volume, error rate, `401`/`403`/`429` counts, p50
and p95 latency, slow requests and per-key counts as JSON from
`InternalAccessLog`, and exits 1 when it finds an anomaly (any `5xx`, `429`,
slow request or request without a valid key, or 10 or more `401`/`403`).

`KAIRO_COMPOSE_PROJECT` overrides the Compose project name (default
`kairo-<env>`), for a VPS that names its stacks differently.

## Behind Cloudflare

Decided on 10-11-2026: Cloudflare proxies both `APP_DOMAIN` and
`STAGING_APP_DOMAIN`, the way the other Lúmina W products work, with SSL/TLS
Full (strict) and `/.well-known/acme-challenge/` kept on HTTP. Every
connection then reaches nginx from a Cloudflare address, so:

- `deploy/scripts/cloudflare-ips.sh <env>` downloads Cloudflare's published
  proxy ranges, validates every line as a network and writes
  `deploy/nginx/real-ip/cloudflare.conf` (`real_ip_header CF-Connecting-IP`
  and one `set_real_ip_from` per range), then checks and reloads nginx. The
  ranges are never written into the repository. A failed download, an
  invalid list or a config nginx rejects keeps the previous file and alerts.
  Cron refreshes it on Mondays at 04:47 UTC (staging 04:52).
- nginx takes the visitor's address from `CF-Connecting-IP` only on a
  connection from one of those ranges; any other connection keeps its own
  address, so the header cannot be forged. Without the file nothing changes,
  but the nginx rate limits then count per Cloudflare node.
- Django counts anonymous clients by the last `X-Forwarded-For` hop, the one
  nginx appends (`NUM_PROXIES = 1`), and the audit log hashes the same hop.

## Daily status

`deploy/scripts/status-report.sh <env>` runs from cron at 12:13 UTC for
production and 12:43 UTC for staging (07:13 and 07:43 in Colombia) and emails
`BACKUP_ALERT_EMAIL` a summary whose subject says OK or ATTENTION:

- disk use of `BACKUP_DIR` and of the Docker data root (ATTENTION above
  `STATUS_DISK_LIMIT`, default 85 %);
- memory available (ATTENTION below `STATUS_MEMORY_MIN_MB`, default 256);
- every service running, and healthy where it has a check; a missing
  service is ATTENTION;
- the newest backup (ATTENTION after 26 hours) and the deployed digest.

`--print` writes the report to the terminal and sends nothing. The external
uptime monitor of the plan is a third-party account (free tier) watching
`https://<APP_DOMAIN>/api/v1/health`; it is configured outside this
repository.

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

## CD workflows

| Workflow | Trigger | What it does |
|---|---|---|
| `cd-staging.yml` | push to `stg` (the daily promotion), or by hand | Builds, scans (Trivy, fails on a fixable CRITICAL) and pushes `stg-<sha>` to GHCR with `shared-cd-docker-publish.yml` of `lumina-w/agents`, then deploys that digest to `kairo-stg` |
| `cd-production.yml` | push to `main` (merged by the owner by hand), or by hand | Same with `main-<sha>`, deployed to `kairo-prod` |
| `deploy-vps.yml` | called by both | On the `mikairo-vps` runner: `mikairo-deploy back <env> <sha> <digest>` as `deploy`, which checks out the commit that built the image (refused if it is not on `stg` or `main`) and runs `deploy/scripts/deploy.sh <env> <digest>` |
| `deploy-front-vps.yml` | called by `deploy-on-dispatch.yml` | On the `mikairo-vps` runner: `mikairo-deploy front <env> <digest>` as `deploy`, which runs `deploy/scripts/deploy-front.sh <env> <digest>` |

- A manual run with the `digest` input redeploys an image already in GHCR
  without building (the way to go back to an earlier image from GitHub;
  `deploy.sh <env> --rollback` does the same on the VPS).
- The deploy job binds the GitHub Environment `staging` or `production`; add
  required reviewers to `production` to hold production deploys for an
  approval. One deploy per environment runs at a time; a newer one waits.
- Until `VPS_DEPLOY_ENABLED` is `true` in the environment the deploy job only
  writes a notice, so pushes publish images while the VPS is not ready.
- The entry point validates every value (component, environment, full commit
  sha, digest) before it runs anything.

Settings of each GitHub Environment (names only; values never in the
repository):

| Name | Kind | Description |
|---|---|---|
| `VPS_DEPLOY_ENABLED` | variable | `true` to deploy; anything else skips |

The old `VPS_SSH_KEY`, `VPS_KNOWN_HOSTS`, `VPS_HOST`, `VPS_USER`,
`VPS_SSH_PORT` and `VPS_DEPLOY_PATH` are unused: delete them, and the
matching key from `~deploy/.ssh/authorized_keys`, once this workflow is on
`stg` and `main`.

On the VPS the deploy user needs: the clone with read access to the
repository (a read-only deploy key), `docker login ghcr.io` with a read-only
packages token, and the setup of "First setup of an environment".

### Deploy runner

`mikairo-vps` is a persistent self-hosted runner on the VPS, registered at the
organization level in the runner group `mikairo-deploy`
(`docs/runner-standard.md` in `lumina-w/engineering-standards`). The group
admits only this repository and only the deploy workflows on their branches,
so no pull request reaches it. It runs as the system user `mikairo-runner`,
which is not in the `docker` group and cannot read the clones: the only thing
it may run is `/usr/local/sbin/mikairo-deploy`, as `deploy`. The clones are
fixed at `/opt/mikairo/staging/mikairo-back` and
`/opt/mikairo/production/mikairo-back`.

Setup, as root on the VPS:

1. Register the runner: `bash register-deploy-runner.sh --product mikairo`
   (the script of `runners/` in `lumina-w/engineering-standards`; it reads
   the registration token without echoing it).
2. `install -o root -g root -m 0755 deploy/runner/mikairo-deploy /usr/local/sbin/mikairo-deploy`.
3. `visudo -cf deploy/runner/sudoers && install -o root -g root -m 0440 deploy/runner/sudoers /etc/sudoers.d/mikairo-deploy`.
4. Check: `sudo -u mikairo-runner sudo -n -l` lists only
   `/usr/local/sbin/mikairo-deploy` as `deploy`.

Reinstall the entry point after any change to `deploy/runner/`.

## Not covered yet

- The external uptime monitor (a third-party account, see "Daily status").
