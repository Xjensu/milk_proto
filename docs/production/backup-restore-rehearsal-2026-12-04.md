# Backup and restore rehearsal — 2026-12-04

## Scope and environment

The user selected the PostgreSQL and MinIO volumes attached to the current Compose project as the backup source, selected this host as the backup destination, and approved a short MinIO stop for a consistent volume snapshot. The project is rooted at `/home/xjensu/Desktop/milk_schedule` and uses project `milk_schedule_empty_20261028_excel_upload_fix`.

The user was unsure whether this host is the production host. These results therefore prove recovery of the selected local Compose volumes; they do not prove that a separate production host has the same data or configuration.

## Backup artifacts

Private backup directory: `/home/xjensu/secure-backups/milk-schedule/20261204T123645Z` (directory mode `0700`; files mode `0600`). Integrity checks are recorded in `SHA256SUMS` and `BACKUP.json`.

| Source | Artifact | Size | SHA-256 |
|---|---|---:|---|
| PostgreSQL database | `postgres.dump` | 262,173 bytes | `9db308b18bd10832131aaadcd43eb92c14a724e35c2ab369b0b74e7ab9c77837` |
| MinIO `/data` volume | `minio-data.tar.gz` | 11,377,562 bytes | `4b61e475b8e9f463be82711b109c91ceb2895c0bc3eea92c9e99b3c8a3951e7c` |

`minio-source-manifest.json` records hashes for objects read before the snapshot. `minio-restore.env` contains only the MinIO runtime environment needed for restore access; it is private and contains credentials.

## Restore results

- PostgreSQL custom archive catalog parsed successfully (612 entries). Restored with `pg_restore --exit-on-error` into a new PostgreSQL 15 container on `--network none`; the restored database had 73 user tables and `schema_migrations`. The temporary container and volume were removed.
- The MinIO volume archive was extracted into a new volume and passed GNU tar's exact archive comparison. A separate container using the same pinned MinIO image started on `--network none`. All 31 objects (64,235,580 bytes) were read from the restored instance and matched the pre-snapshot object inventory and SHA-256 values. The temporary container and volume were removed.
- The source MinIO container was stopped only for the volume snapshot and returned to `healthy`. PostgreSQL, MinIO, and the API container were healthy after the rehearsal.
- `RESTORE-TEST.json` contains the machine-readable results.

## Encryption-key finding

The four configured buckets (`uploads`, `media-quarantine`, `media-clean`, and `milk-schedule-notices`) have no bucket-level encryption configuration. All stored objects were readable from the restored volume without a static KMS key file. The source MinIO container nevertheless has `MINIO_KMS_SECRET_KEY_FILE=kms_master_key`; the referenced file was not present at the container root or `/data`, and the variable's configured file was not used during restore. This is not evidence that future SSE-KMS writes are configured correctly. MinIO documents this variable as the path to a static KMS key file and describes static keys as intended for testing/evaluation, not production: [Server-Side Encryption settings](https://docs.min.io/aistor/reference/aistor-server/settings/server-side-encryption/).

## Remaining production gate

Do not treat this rehearsal as production backup approval until the deployment operator confirms that these are the production data volumes and validates the production environment's own backup and restore. The running Compose checkout still resolves to workstation image tags through `.excel-upload.compose.yml`; it is not configured for the published release selectors. No application upgrade or migration was performed.
