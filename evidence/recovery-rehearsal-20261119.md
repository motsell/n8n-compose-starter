# n8n recovery rehearsal — 19 November 2026

Would the original owner still be able to sign in, and would a credential created before the backup still work? MOTSELL Engineering tested both on n8n 2.48.4 with PostgreSQL 17.12 in an isolated Ubuntu ARM64 VM using Docker Compose. All data and credentials were disposable fixtures. This was a separate exercise from the [17 November starter ZIP test](runtime-check.json).

## Six rounds of checks

Each round had nine documented cases: one accepted synthetic request, six invalid fixtures and two authentication failures.

| Phase | Accepted (200) | Invalid input (400) | Authentication denied (403) |
| --- | ---: | ---: | ---: |
| Original — editor Test URL | 1 | 6 | 2 |
| Original — published local URL | 1 | 6 | 2 |
| Restored instance — local URL | 1 | 6 | 2 |
| Restored instance — after VM reboot | 1 | 6 | 2 |
| Independent fresh import — editor Test URL | 1 | 6 | 2 |
| Independent fresh import — published local URL | 1 | 6 | 2 |
| **Total matched expected results** | **6** | **36** | **12** |

All 54 documented checks passed. Authentication failures were rejected before the fixture response branch; no test secret appeared in response bodies or headers. The webhooks were local to the lab, not exposed to the public internet. The test included additional positive calls, so 54 is the number of documented checks, not the total number of HTTP requests.

## What survived recovery

We stopped the original n8n before taking a consistent PostgreSQL dump and application-volume backup. The source volumes were preserved; the restoration used new volumes, the original configuration and the original encryption key. Four private backup files matched their recorded source hashes; the compressed archives passed readback.

On the restored instance, the original owner signed in, and the same stored encrypted credential and private webhook path worked without resetting the owner or replacing the credential. We then shut down and booted the whole VM and repeated the nine checks successfully. A third, fresh instance imported the workflow independently, with its own test identity and newly configured synthetic credential and private path. It passed both editor and published-URL checks; it was not a restoration of the original.

## A retention limit we observed

During the short test, execution payloads remained after records were marked deleted, despite the execution-saving settings:

| Instance or snapshot | Soft-deleted rows with payloads still present |
| --- | ---: |
| Original | 15 / 15 |
| Restored | 22 / 22 |
| Restored after reboot | 29 / 29 |
| Fresh import | 15 / 15 |

These snapshots are not independent totals. The retained payloads included disposable synthetic authorization data. Saving settings do not establish immediate erasure; we did not measure the pruning interval or verify physical deletion. Use synthetic data for rehearsal, keep test secrets and backups private, and verify the retention behavior you need separately.

After testing, all three lab workflows were unpublished and all six task containers stopped. The disposable VM was deleted; the restricted synthetic backups were retained privately. No customer data, production credentials or live services were involved.

The result covers this n8n **2.48.4** recovery exercise on ARM64 only. It is not evidence of n8n 3.x compatibility, x86 behavior, production migration, performance, high availability or security certification.
