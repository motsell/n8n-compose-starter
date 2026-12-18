# Self-hosted n8n with PostgreSQL and Caddy

An independent MOTSELL starter for running your own n8n instance on a Linux host. It contains Docker Compose configuration, a private owner-bootstrap procedure and a configuration generator. You manage the installation and its data; this is not a hosted or managed n8n service.

- [Install and operate the starter (English)](README.en.md)
- [Установка и обслуживание (русский)](README.ru.md)
- [n8n 3.x への移行と復元の検証（日本語）](guides/n8n-3-upgrade-rehearsal.ja.md)
- [Atualização do n8n 3.4.2 e teste de restauração (Português do Brasil)](guides/n8n-3-upgrade-restore.pt-BR.md)
- Compare monthly hosting costs before choosing a host: [calculator (EN)](https://motsell.com/en/n8n-vps?utm_source=github&utm_medium=referral&utm_campaign=n8n_starter_20261119&utm_content=calculator_en#calculator) · [калькулятор (RU)](https://motsell.com/ru/n8n-vps?utm_source=github&utm_medium=referral&utm_campaign=n8n_starter_20261119&utm_content=calculator_ru#calculator). n8n Cloud and third-party API fees are separate.
- Current 3.4.2 configuration: [GitHub releases](https://github.com/motsell/n8n-compose-starter/releases).
- [Previous 2.48.4 starter ZIP](https://motsell.com/downloads/motsell-n8n-compose.zip) · SHA-256: `ca0025df36ead128f9588beda6431becca3aacbba3c2e4900d710362f846a6bc`

The first owner setup uses a loopback-bound HTTP endpoint reached through SSH; public HTTPS is enabled only afterwards. PostgreSQL is not exposed on a host port. Run the configuration generator rather than reusing the `.env.example` placeholders. Keep the generated `.env` and its encryption key private, and back them up with PostgreSQL and application data.

## What we verified

A separate [fresh 3.4.2 starter rehearsal](evidence/n8n-full-starter-20261202.md) on 2 December verified private owner setup, Caddy HTTPS, backup, container recreation and independent restoration of PostgreSQL, application and Caddy volumes. The runtime used an internal network and local CA; host port publishing, SSH and public ACME were outside the test. The configuration now defaults to 3.4.2.

On November 17, 2026, MOTSELL tested the previous 2.48.4 ZIP in an isolated Linux ARM64 VM with PostgreSQL 17 and Caddy. The [sanitized runtime record](evidence/runtime-check.json) reports:

- Private owner setup, a real published POST webhook and successful use of an encrypted synthetic credential.
- HTTPS through Caddy, and a secure, HttpOnly authentication cookie.
- Service recreation, restoration into a fresh Compose project, and a VM reboot; the original owner login, published webhook and synthetic credential still worked.

The test used a local Caddy certificate authority. Public DNS and public ACME certificate issuance, x86-64, production traffic, external paid integrations and high availability were not tested. This is a recovery and installation test, not a VPS performance benchmark. Review upstream security updates and rehearse restoration on your own test instance before production use.

## Moving an existing n8n instance to another VPS?

Keep the original encryption key and private configuration, a consistent PostgreSQL backup, application data and any external storage. A workflow export alone is not a full instance recovery. Restore in isolation with the matching n8n version, verify owner access, credential decryption and a safe published webhook, then agree on a cutover and rollback. Do not run duplicate production automations. See [upstream backup and restore documentation](https://github.com/n8n-io/n8n-docs/blob/main/docs/deploy/host-n8n/keep-n8n-running/backup-and-restore.md). MOTSELL's [free Compose migration checklist Action](https://github.com/marketplace/actions/motsell-compose-migration-checklist) flags configuration dependencies; it is not a backup or validator.

Leaving Pipedream Workflows? [An export and replacement checklist](guides/pipedream-workflows-export.md) covers inventory, saved state and acceptance tests; it is not a converter or a compatibility guide.

### Preparing for n8n 3.x?

On December 2, 2026, [n8n 3.4.2](https://github.com/n8n-io/n8n/releases/tag/n8n%403.4.2) was released, and the [Docker `stable` tag](https://hub.docker.com/v2/repositories/n8nio/n8n/tags/stable) pointed to it. You can stay on a supported 2.x release while preparing the upgrade: n8n plans security and critical fixes for 2.x for 12 months after 3.0 becomes stable. Support for 1.x ends December 31, 2026. The upgrade path is 1.x → 2.x → 3.x, with a full backup and recovery rehearsal before each transition. Installations using npm/npx must migrate to a Docker-based deployment before 3.x. See [n8n's upgrade guidance](https://support.n8n.io/article/how-do-i-prepare-for-n-8-n-3-0) and the [Migration Report documentation](https://docs.n8n.io/changelog/v30-migration-tool).

For a new installation the starter now defaults to **n8n 3.4.2**. Do not apply it over an existing installation. Going back from 3.x requires restoring the pre-upgrade backup, not just changing the image tag. See the major-upgrade checklist in the [English instructions](README.en.md#backups-and-updates) or [русской инструкции](README.ru.md#проверка-данные-и-обновления).

On 28 November, a separate Linux x86-64 lab upgraded n8n 2.49.8 to **3.4.1 prerelease**, including the legacy filesystem-storage transition, then recovered 2.49.8 from the original backup. [Read the five-phase rehearsal results](evidence/major-upgrade-rehearsal-20261128.md). This did not test the starter or Caddy on 3.x.

On 2 December, a separate public CI lab upgraded n8n 2.49.9 to stable 3.4.2, recreated the container and restored the original backup to new PostgreSQL and application volumes on 2.49.9. At every checkpoint the same owner could sign in, the original encrypted credential still authorized the webhook and one test file remained intact. [See the run and results](evidence/stable-upgrade-restore-20261202.md). The isolated test used synthetic data.

### Verify the restored behavior, not just the workflow list

A second MOTSELL Engineering lab on 19 November 2026 used n8n 2.48.4 and PostgreSQL 17.12 in an isolated local Ubuntu ARM64 VM. Six sets of nine synthetic webhook checks passed (54 checks), including the original local instance, a separate full restoration, an actual VM reboot and a fresh independent import. On the restored instance, the original owner could sign in and the original encrypted synthetic credential and private webhook path worked without creating a replacement credential. These are laboratory acceptance checks, not a production migration guarantee. [Read the six-round recovery results and observed retention limits](evidence/recovery-rehearsal-20261119.md).

For your isolated recovery rehearsal, check the existing owner, a real credential-bearing operation using disposable test credentials, the expected response and rejection of invalid requests. If restart persistence matters, repeat the checks after a controlled restart. Do not enable duplicate production automations or use actual customer data in a test.

Execution-saving settings are not an immediate erasure guarantee. In our short synthetic test, execution payloads could remain after records were marked deleted. This is consistent with [n8n's documented delayed pruning](https://github.com/n8n-io/n8n-docs/blob/main/docs/deploy/host-n8n/configure-n8n/scaling/manage-execution-data.md); we did not measure the pruning interval or physical erasure. Restrict access to test secrets and backups, use disposable synthetic inputs, and separately verify the retention policy your application requires. Never publish a database backup or exported credential.

Read the migration and recovery steps in the [English n8n guide](https://motsell.com/en/guides/vps-for-n8n?utm_source=github&utm_medium=referral&utm_campaign=n8n_starter_20261119&utm_content=migration_guide_en) or [руководстве по переносу n8n](https://motsell.com/ru/guides/vps-dlya-n8n?utm_source=github&utm_medium=referral&utm_campaign=n8n_starter_20261119&utm_content=migration_guide_ru).

For a possible new host, see [current MOTSELL VPS plans (EN)](https://motsell.com/en/n8n-vps?utm_source=github&utm_medium=referral&utm_campaign=n8n_starter_20261119&utm_content=readme#order) or [тарифы VPS для n8n (RU)](https://motsell.com/ru/n8n-vps?utm_source=github&utm_medium=referral&utm_campaign=n8n_starter_20261119&utm_content=readme_ru#order).

Localized VPS and Compose migration notes: [Deutsch](https://github.com/motsell/motsell/blob/main/notes/vps-docker-n8n.de.md) · [Español](https://github.com/motsell/motsell/blob/main/notes/vps-docker-n8n.es.md) · [Français](https://github.com/motsell/motsell/blob/main/notes/migration-docker-compose-postgresql.fr.md) · [日本語](https://github.com/motsell/motsell/blob/main/notes/vps-docker-n8n.ja.md) · [Português (BR)](https://github.com/motsell/motsell/blob/main/notes/docker-compose-dev-producao-postgres.pt-br.md) · [中文](https://github.com/motsell/motsell/blob/main/notes/n8n-docker-migration-alipay.zh-cn.md). You are free to choose another suitable Linux host. n8n itself is separately licensed; review the [upstream license](https://github.com/n8n-io/n8n/blob/master/LICENSE.md). This mirror contains configuration and instructions, not n8n binaries, and does not grant a new software license or imply affiliation with n8n.
