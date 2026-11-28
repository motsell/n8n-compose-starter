# n8n 2.49.8 → 3.4.1 prerelease: major-upgrade rehearsal

On 28 November 2026, MOTSELL Engineering tested whether a self-hosted n8n installation could still retrieve files created before a major upgrade. The experiment used Docker on isolated Linux x86-64 (amd64), PostgreSQL 17, and pinned images for n8n 2.49.8 and 3.4.1. **3.4.1 was a prerelease**, not a stable production release. All data and credentials were synthetic.

## Five phases, all passed

| Phase | n8n | What passed |
| --- | --- | --- |
| Seed | 2.49.8 | Published a synthetic workflow and saved its first generated file using the legacy filesystem directory. |
| Legacy restart | 2.49.8 | Removed the explicit storage-path override and restarted. The existing legacy directory and original file still worked. |
| Upgrade | 3.4.1 prerelease | Started the new version on the same database and application volumes. The directory transitioned automatically to `storage`; the original file was unchanged, and a new file could be generated and retrieved. |
| Restart after upgrade | 3.4.1 prerelease | Recreated the n8n container. Both the original file and the first file generated under 3.4.1 remained retrievable; another fresh file worked. |
| Independent recovery | 2.49.8 | Restored the pre-upgrade database and whole application volume into new volumes. The original historical file and a new execution worked again. |

At each phase the original owner identity, workflow, stored credential and credential binding were checked. The published workflow still ran at its existing private URL: an authorized synthetic request produced a fresh file with the expected bytes, and unauthorized test requests were rejected without a new successful execution. No replacement credential, owner reset or workflow re-import was used after setup.

## What rolled back, and how

A fresh 2.49.8 installation would not demonstrate migration of the existing `binaryData` directory. We explicitly seeded that legacy layout, restarted without forcing the storage path and verified that n8n was still using it. During the 3.4.1 upgrade the directory changed to `storage` without manual file relocation. The historical file matched the original bytes through the upgrade, restart and recovery. This is one filesystem-storage scenario, not an exhaustive test of the storage changes described in [n8n's v3 breaking changes](https://docs.n8n.io/changelog/v30-breaking-changes).

Before upgrading, the scoped [Migration Report](https://docs.n8n.io/changelog/v30-migration-tool) returned four rows and no blocking findings for this synthetic instance. With n8n stopped, we backed up PostgreSQL and the complete application volume. Recovery used that unchanged backup in new volumes after the upgraded instance was stopped, retaining the original private configuration and encryption key. It did not reuse the upgraded database or simply change the image tag. The isolated lab resources were removed after verification.

## Limits

This is a separate experiment from the [19 November n8n 2.48.4 recovery rehearsal](recovery-rehearsal-20261119.md). It did not test this Compose starter end to end, Caddy, public networking, npm-to-Docker migration, other workflows and integrations, scale, or a stable n8n 3.x release. It does not establish that your instance will upgrade successfully. Review the upstream breaking changes, run the Migration Report against your own installation, and rehearse recovery of your own pre-upgrade backup in isolation before migrating.
