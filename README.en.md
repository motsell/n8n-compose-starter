# n8n on a VPS: Docker Compose, PostgreSQL and HTTPS

A MOTSELL configuration starter for installing ordinary n8n on a fresh Linux VPS.
It is not a preinstalled or managed service. n8n Cloud, external APIs and
application administration are separate from VPS rental.

## Prerequisites

Use a fresh Linux VPS with Docker Engine, Compose v2, Python 3.9+, SSH access,
a domain you control and unused TCP ports 80/443. Do not overlay an existing
n8n deployment. The starter defaults to n8n 3.4.2, tested on 2 December 2026.
Check the current stable release and its requirements before installing.
PostgreSQL 17 and Caddy 2 track their major branches, so pull may update patches.
This starter does not include AI Assistant, a sandbox or queue mode.

Already have a suitable Linux VPS? Use it. If you still need a server, compare
the [current VPS plans for n8n](https://motsell.com/en/n8n-vps?utm_source=github&utm_medium=referral&utm_campaign=n8n_starter_20261119&utm_content=install_readme_en#order)
and [monthly self-hosting costs](https://motsell.com/en/n8n-vps?utm_source=github&utm_medium=referral&utm_campaign=n8n_starter_20261119&utm_content=install_calculator_en#calculator).
The MOTSELL entry plan at preparation time is 2 CPU / 4 GB RAM / 40 GB SSD
for $10.90 per month. Workload capacity is not guaranteed by the configuration
alone. The actual order total is shown before payment.

## 1. Configure a separate folder on the new VPS

Install Docker using the official instructions for your distribution. Check:

```sh
docker --version
docker compose version
python3 --version
```

Inside the extracted starter folder, provide your hostname and real email:

```sh
python3 configure.py --domain n8n.your-domain.tld --email admin@your-domain.tld --timezone UTC
docker compose config --quiet
```

The script only creates `.env`, with three different random secrets and mode 600.
It refuses to overwrite an existing file. Keep `.env` private and retain its
encryption key: you need it to restore n8n's saved credentials.

## 2. Create the owner privately

On the VPS, start only the database and n8n using the private bootstrap override:

```sh
docker compose -f compose.yaml -f compose.bootstrap.yaml up -d postgres n8n
docker compose -f compose.yaml -f compose.bootstrap.yaml ps
```

On your own computer, open a separate terminal. Replace `SERVER_IP` and the SSH user:

```sh
ssh -N -o ExitOnForwardFailure=yes -L localhost:15678:127.0.0.1:5678 root@SERVER_IP
```

Open http://localhost:15678 and create the n8n owner with your own password.
The editor is not exposed to the Internet during this step. Keep access to your
computer private. Bootstrap HTTP is restricted to loopback behind the SSH tunnel.
Do not enable public access until the owner exists.

## 3. Enable public HTTPS

Point the hostname's A record to the VPS IPv4. If an AAAA record exists, it must
also reach this server. Correct a stale AAAA record with your DNS provider.
Make TCP 80/443 reachable. Then run on the VPS:

```sh
docker compose --profile public up -d
docker compose --profile public ps
docker compose logs --tail=40 caddy
```

Do not include `compose.bootstrap.yaml` here. The base configuration restores
HTTPS URLs and secure cookies. Caddy requests a certificate for your hostname;
issuance requires working DNS and connectivity. Open your HTTPS URL, sign in
as the owner and check the webhook URLs displayed by n8n. Close the SSH tunnel.

Only Caddy publishes 80/443 publicly. PostgreSQL has no host port, and n8n's
5678 remains bound to 127.0.0.1. Readiness check:

```sh
docker compose exec -T n8n node -e "fetch('http://127.0.0.1:5678/healthz/readiness').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"
```

Test a Webhook / Respond to Webhook workflow using its test URL, then its
published production URL. A working editor is not an integration test.

## Backups and updates

Retain the database, application data and `.env`, and test restoration on a
separate instance. A database dump alone is not a complete backup. Volumes are
`postgres_data`, `n8n_data`, `caddy_data` and `caddy_config` in this Compose project.
Do not use `docker compose down -v` for an ordinary restart: it deletes volumes.
Editing `.env` does not change an existing database role's password.
When preparing a separate restore, check that the destination volumes are empty.
Docker can populate a new volume from files in an image; see
[volume-nocopy](https://docs.docker.com/engine/storage/volumes/#mounting-a-volume-over-existing-data).
Never clear an existing application volume to force a restore.

### Before a major upgrade

On 2 December 2026, [n8n 3.4.2](https://github.com/n8n-io/n8n/releases/tag/n8n%403.4.2)
was released, and the [Docker `stable` tag](https://hub.docker.com/v2/repositories/n8nio/n8n/tags/stable) pointed to it.
You can stay on a supported 2.x release while preparing the upgrade: n8n plans security
and critical fixes for 2.x for 12 months after 3.0 becomes stable. Read the
[official migration guidance](https://support.n8n.io/article/how-do-i-prepare-for-n-8-n-3-0) before changing major versions:

1. Plan the route: 1.x → 2.x → 3.x. Support for 1.x ends 31 December 2026.
   npm/npx installations must move to a Docker-based deployment before 3.x.
   Do not install this fresh-server starter over an existing instance.
2. Before each major transition, including 1.x → 2.x, keep a full backup and
   the original version. Rehearse restoration in a separate, isolated
   environment. Restore the database, application data, configuration,
   encryption key and external storage. Prevent duplicate production automations
   and production webhooks on the copy. In a disposable synthetic rehearsal,
   create a test credential before taking the backup.
3. Before moving from 2.x to 3.x, open
   **Settings → Migration Report**. The instance owner or an admin can review
   both workflow and instance findings; other users see only workflows they
   can edit. The report is available from 2.39. Check any automatic fixes
   before publishing, resolve the findings and read the
   [3.x breaking changes](https://docs.n8n.io/changelog/v30-breaking-changes).
4. Rehearse each upgrade in isolation. After restoration and after the upgrade,
   verify owner access, use of the same restored test credential without
   recreating it, and representative workflows before any production cutover.
5. Reverting the image tag after a 3.x upgrade is not a rollback. Return to
   the original version by restoring the pre-upgrade backup in isolation.

The original 2.48.4 starter and earlier recovery rehearsal used
synthetic data. A [separate rehearsal](https://github.com/motsell/n8n-compose-starter/blob/main/evidence/major-upgrade-rehearsal-20261128.md)
verified the transition of existing execution files and recovery from the
original backup on 2.49.8 → 3.4.1 prerelease. That particular test did not include Caddy. Rehearse your chosen version on an isolated restored copy
before changing `N8N_VERSION` in production.

On 2 December, a separate public CI lab upgraded n8n 2.49.9 to stable 3.4.2, recreated the container and restored the original backup to new PostgreSQL and application volumes on 2.49.9. At every checkpoint the same owner could sign in, the original encrypted credential still authorized the webhook and one test file remained intact. [See the run and results](https://github.com/motsell/n8n-compose-starter/blob/main/evidence/stable-upgrade-restore-20261202.md). The isolated test used synthetic data.

A separate [fresh 3.4.2 starter rehearsal](https://github.com/motsell/n8n-compose-starter/blob/main/evidence/n8n-full-starter-20261202.md) on 2 December verified private owner setup, Caddy HTTPS, backup, container recreation and independent restoration of PostgreSQL, application and Caddy volumes. The runtime used an internal network and local CA; host port publishing, SSH and public ACME were outside the test.

For routine updates within a supported release line, back up first, read
release notes, update `N8N_VERSION` in `.env`, then use
`docker compose --profile public pull` and `docker compose --profile public up -d`.
There is no automatic updater. Execution history is pruned after 168 hours;
container logs are bounded. Choose your own retention, protection and monitoring.

## Sources

- https://docs.n8n.io/deploy/host-n8n/install-options/use-a-cloud-provider/use-docker-compose
- https://docs.n8n.io/hosting/configuration/configuration-examples/webhook-url/
- https://docs.docker.com/engine/install/ubuntu/
- https://caddyserver.com/docs/automatic-https
