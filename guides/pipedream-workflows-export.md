# Pipedream Workflows shutdown: a migration checklist after export

Pipedream will shut down Workflows and String on March 31, 2027, and delete Workflows data, including its connected-account credentials, by April 30. [Pipedream's announcement](https://pipedream.com/docs/workflows) confirms that Connect is unaffected. Your replacement needs to work before the March deadline.

A workflow can execute every step correctly after migration and still produce the wrong report. If yesterday's checkpoint wasn't transferred, today's scheduled job can start from the wrong state.

## Read the manifest before rebuilding anything

The [official export guide](https://pipedream.com/docs/workflows/export-workflows) explains that each project archive contains a manifest and JSON describing the latest deployed versions of workflows. Export one project at a time; your plan must include File Stores. Open `manifest.json` locally and compare the inventory with your list of jobs.

- Is `truncated` false? Each export is limited to 500 workflows or 256 MB of workflow content, whichever comes first. If truncated, check the skipped entries and follow the official guide for separate project exports.
- Are your jobs marked `exported`? Never-deployed workflows and those omitted because of the export limit have different statuses. Investigate missing jobs.
- Check each workflow's `warnings` list. Assign an owner to any missing setting or connection it identifies.

Keep the archive private: it can contain application code, configured values and identifiers, even with credential redaction.

## Account for the things outside the ZIP

Pipedream's export preserves workflow definitions, not the state of the entire service. It omits secret values, environment variables, connected-account credentials, event history, data stores, stored files and source code for private multi-file components.

Identify each job's dependencies while you can still inspect them. Preserve required data and source through authorized exports and backups. Keep sensitive configuration in your approved secret-management system and recreate connections through supported authorization procedures. Never put secrets into migration notes or external conversion services.

## Agree on a test before choosing the replacement

Take a hypothetical daily job that reads an inventory CSV, groups its rows by category and produces a summary. It has already processed batch 41. Rehearse batch 42 with a synthetic CSV and a test destination, without contacting the real inventory system. Write down what the replacement must do before switching it on:

| Check | Evidence to collect |
| --- | --- |
| Input and output | Five rows in category A and two in B produce counts of 5 and 2; the saved checkpoint advances from 41 to 42. |
| Schedule | The configured time and timezone match the old job. |
| Failure | A missing or invalid file is reported; no misleading summary is written. |
| Retry | Running batch 42 twice leaves one summary and keeps the checkpoint at 42. |
| Recovery | A separate restored instance retains the saved settings and checkpoint 42, does not duplicate its summary and can accept the next batch. |

Choose the destination based on these tests. With self-hosting you control the database and runtime, but manage updates, monitoring, access and backups. Size a Linux VPS for the combined workload, including its database.

For an example of a recovery rehearsal on self-hosted infrastructure, our [n8n setup and migration guide](https://motsell.com/en/guides/vps-for-n8n) documents a November 17, 2026 lab with n8n 2.48.4, PostgreSQL and Caddy. We restored into a fresh instance and checked owner access and a stored test credential after reboot. This was an n8n recovery test; it did not convert a Pipedream workflow or validate compatibility with its components.

At cutover, pause the old schedule before enabling the new one. Record the last successful run and verify the first replacement output. If the new job has written data, reconcile those changes before reverting. Retain a tested recovery copy; the old service ceases to be a fallback after shutdown.

*Disclosure: MOTSELL Engineering operates a self-managed VPS hosting service. AI assisted with drafting this article; the linked lab results describe an actual synthetic recovery test.*
