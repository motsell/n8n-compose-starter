# Self-hosted n8n with PostgreSQL and Caddy

An independent MOTSELL starter for running your own n8n instance on a Linux host. It contains Docker Compose configuration, a private owner-bootstrap procedure and a configuration generator. You manage the installation and its data; this is not a hosted or managed n8n service.

- [Install and operate the starter (English)](README.en.md)
- [Установка и обслуживание (русский)](README.ru.md)
- [Original starter ZIP](https://motsell.com/downloads/motsell-n8n-compose.zip) · SHA-256: `ca0025df36ead128f9588beda6431becca3aacbba3c2e4900d710362f846a6bc`

The first owner setup uses a loopback-bound HTTP endpoint reached through SSH; public HTTPS is enabled only afterwards. PostgreSQL is not exposed on a host port. Run the configuration generator rather than reusing the `.env.example` placeholders. Keep the generated `.env` and its encryption key private, and back them up with PostgreSQL and application data.

## What we verified

On November 17, 2026, MOTSELL tested the exact published ZIP in an isolated Linux ARM64 VM with n8n 2.48.4, PostgreSQL 17 and Caddy. The [sanitized runtime record](evidence/runtime-check.json) reports:

- Private owner setup, a real published POST webhook and successful use of an encrypted synthetic credential.
- HTTPS through Caddy, and a secure, HttpOnly authentication cookie.
- Service recreation, restoration into a fresh Compose project, and a VM reboot; the original owner login, published webhook and synthetic credential still worked.

The test used a local Caddy certificate authority. Public DNS and public ACME certificate issuance, x86-64, production traffic, external paid integrations and high availability were not tested. This is a recovery and installation test, not a VPS performance benchmark. Review upstream security updates and rehearse restoration on your own test instance before production use.

For a possible host, see [MOTSELL Linux VPS plans and the n8n setup guide](https://motsell.com/en/n8n-vps?utm_source=github&utm_medium=referral&utm_campaign=n8n_starter_20261119&utm_content=readme). You are free to choose another suitable Linux host. n8n itself is separately licensed; review the [upstream license](https://github.com/n8n-io/n8n/blob/master/LICENSE.md). This mirror contains configuration and instructions, not n8n binaries, and does not grant a new software license or imply affiliation with n8n.
