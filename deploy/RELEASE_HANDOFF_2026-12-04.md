# Deployment handoff: admin workspace and access control

Status: the earlier source commits and production-hardening API changes are pushed. Images containing the latest hardening have not been published, and no production deployment has been performed. The API suite passes locally; deployment gates remain open.

## Exact source revisions

| Component | Repository / branch | Commit |
| --- | --- | --- |
| Web (Rails and React) | `Xjensu/milk_schedule_frontend`, `codex/admin-react-redesign-v2-2026-12-02` | `f033dda1099ed312adc608f96b8f0571decd83d1` |
| API and API-backed workers | `Xjensu/milk_schedule_api`, `codex/day-planner-20261103` | `e0a1b8634c9b42b47b40a12aabb4df4a3d4bfda0` |

These are independent repositories, not submodules. Build each image using its own repository root as the Docker build context, after checking out and verifying the exact revision. The web Dockerfile builds React and precompiles Rails assets. Build and publish the intended platform, tag uniquely, record registry digests and verify the remote manifests. Local tags `milk-web:multi-roles-local` and `milk-api:multi-roles-local` are workstation-only and are not published release tags.

### Image publication handoff

Suggested immutable registry tags for this release candidate (confirm they are unused before pushing):

- API and every API-backed worker: `xjensu/table-api:2026-12-04-session-hardening-1`.
- Rails and React web: `xjensu/table-bsut-by:2026-12-04-admin-scoped-1`.
- Retain the scheduler/base tag `2026-10-12-1`, edge `2026-10-28-1`, MinIO initializer `2026-10-17-1`, and Excel processor `2026-11-03-planner-groups-compact-1`.

A read-only Docker Hub check on 2026-12-04 found both proposed API/web tags absent, while the current published tags resolved successfully. Recheck immediately before publication because registry state can change.

Build from clean detached checkouts of the commits above. The API Dockerfile context is `apps/api_geteway`; the web Dockerfile context is `apps/schedule_web`:

```bash
git -C apps/api_geteway checkout --detach e0a1b8634c9b42b47b40a12aabb4df4a3d4bfda0
git -C apps/schedule_web checkout --detach f033dda1099ed312adc608f96b8f0571decd83d1
docker buildx build --platform linux/amd64 \
  -t xjensu/table-api:2026-12-04-session-hardening-1 --push apps/api_geteway
docker buildx build --platform linux/amd64 \
  -t xjensu/table-bsut-by:2026-12-04-admin-scoped-1 --push apps/schedule_web
docker buildx imagetools inspect xjensu/table-api:2026-12-04-session-hardening-1
docker buildx imagetools inspect xjensu/table-bsut-by:2026-12-04-admin-scoped-1
```

Record the returned remote manifest digests in the release record and verify the pushed platform manifests. Use those tags in the production `.env.local` selectors. Generate the deployment-only archive from the release infrastructure checkout after its source snapshot is clean:

```bash
python3 deploy/bin/package-release.py 2026-12-04-admin-scoped-release-1 \
  --base-tag 2026-10-12-1 \
  --api-tag 2026-12-04-session-hardening-1 \
  --web-tag 2026-12-04-admin-scoped-1 \
  --edge-tag 2026-10-28-1 \
  --minio-init-tag 2026-10-17-1 \
  --excel-tag 2026-11-03-planner-groups-compact-1
```

The package helper records the source revisions and creates `dist/milk-schedule-2026-12-04-admin-scoped-release-1.tar.gz`; it excludes local secrets and application source. It works without a workstation `.env.local`: when that file is absent, it temporarily uses `.env.example` for Compose validation and removes the temporary file afterward. Do not include the workstation `.excel-upload.compose.yml` override in a production checkout. It forces local-only image tags and would override the published selectors.

After extracting the archive into the configured production checkout, run `sudo python3 deploy/bin/verify-release.py` before pulling images. It compares the effective Compose image set with `RELEASE.json`, rejects dirty source manifests, and resolves each registry reference to its current manifest digest. It is read-only and requires the configured `.env.local`, Docker Compose, registry access, and Docker Buildx. Record the printed digests in the release record; a missing tag, selector mismatch, or inaccessible registry image stops the cutover.

## Functional changes

- Multi-role accounts; faculty and department scopes; separate `references.manage` and `schedule.publish` grants. API checks authorization and scope per request, validates account grants, and rejects stale tokens after access changes.
- Role-aware navigation and admin actions, account creation and feedback fixes, and an append-protected security audit table plus audit triggers. Application database credentials need the privileges required by the migrations; normal application access should not own or bypass audit protections. Database owners can still disable triggers.
- Schedule grid and lesson transfers, including drag and drop, cancellation/restoration and optional teacher/room assignments; calendar periods, week parity, holiday makeup dates, conflict and restriction handling; improvements to workload, teacher cabinet, reservations and public schedule display.
- The authorization review and role matrix are in `docs/security/access-control-review-2026-12-04.md`. Some specialized bulk operations do not provide complete per-row before/after audit records.

## Database and update sequence

Back up the existing PostgreSQL database and object storage, confirm restore procedure, and determine the current migration version. **Release gate:** this repository does not include a verified production backup/restore procedure for PostgreSQL or MinIO. The deployment guide's reference to an “established backup procedure” must be resolved with the production operator before cutover: identify the actual backup mechanism, retention/location, credentials/key dependencies, and owner; produce a backup; and verify restoration in an isolated environment. Do not treat a plain `mc mirror` copy as a complete MinIO recovery point when object version history or metadata must be retained. No production backup or restore was run as part of this local preparation. This release adds the following API migrations; apply every pending migration in order using the new API image:

1. `20261126120000_create_week_parity_overrides.rb`
2. `20261130120000_create_week_parity_anchors.rb`
3. `20261201120000_add_cancelled_destination_to_event_transfers.rb`
4. `20261201130000_add_holiday_makeup_date.rb`
5. `20261201140000_add_dated_assignment_overrides.rb`
6. `20261203120000_allow_empty_transfer_teachers.rb`
7. `20261203150000_add_account_roles.rb` (backfills `roles` from the existing `role`)
8. `20261203160000_add_scoped_permission_grants.rb` (grants and security audit)
9. `20261204120000_add_account_session_version.rb` (invalidates existing access and refresh sessions; users must sign in again)
10. `20261204130000_fix_excel_file_timestamp_defaults.rb` (corrects future Excel timestamp defaults)

Check migration history rather than assuming the installation starts at the previous release. Coordinate a maintenance window or otherwise prevent old and new application processes from accepting writes during schema and service cutover; backward compatibility of mixed versions has not been verified. Select the published API image, then use `deploy/bin/db.sh migrate` and `deploy/bin/db.sh version` per `deploy/DEPLOYMENT_GUIDE.md`; verify all expected migration records. Start the new API and check readiness, then recreate the web service and all services using `API_IMAGE`, including generation, outbox, media, notice workers and ops console as appropriate. Confirm effective images with `deploy/bin/compose.sh config --images`: local compose overrides can supersede `.env.local` selectors. Keep the existing project name, volumes and unrelated component image versions.

Do not seed an existing production database. For a new installation only, the seed creates the initial administrator using private `SEED_ADMIN_EMAIL` and `SEED_ADMIN_PASSWORD`; the password must be at least 20 characters. Never copy workstation `.env.local`, generated tokens or credentials into a release. Use existing production secret management and application settings; no newly required runtime secret is established by this change. Verify the deployed values and service discovery according to the existing runbook without logging secrets.

Plan rollback together with the database backup: rolling back images alone after these schema and audit changes has not been validated. Do not reset the database or remove volumes.

## Release gate and verification

### Local production-candidate image smoke check

Built local-only candidate images from the exact pushed source revisions above:

- API and API-backed workers: `milk-api:production-candidate-session-version-2026-12-04`, image ID `sha256:029c967961a221d2fdab192e46fdbe98e59875996a846fc513e2729131c0b0a9`.
- Rails and React web: `milk-web:production-candidate-admin-scoped-2026-12-04`, image ID `sha256:cb74f66dc5974d14f1e27a3492a13b585f1863fb64ed1b82df2ad36519f5dbad`.

The web image built with its production Dockerfile. The candidate API and web were then run together on the local Compose network against a disposable clone of `milk_schedule_test` and a separate temporary Redis container. The API readiness probe returned HTTP 200; the web readiness probe returned HTTP 200 after it reached the candidate API; and the candidate outbox worker reached healthy status with a heartbeat. The initial web probe was 503 while the temporary API DNS alias was not attached; after correcting the temporary harness alias, the paired probes passed. All candidate containers, the scratch database and Redis container were removed. The normal stack continued using its previous images and its application database was not changed.

These are local image IDs, not registry digests. The images have not been published or deployed. The web smoke used readiness only and does not prove browser workflows, authorization across every role, object-storage worker behavior or an old/new version overlap. Publish uniquely tagged images only after choosing the final release set, record the remote manifest digests, and retain the local IDs below as build evidence.

- React lint, typecheck and production build passed; Rails tests: 1 run, 3 assertions; focused API authorization specs: 95 examples, 0 failures. Ruby syntax and Git whitespace checks passed.
- Full API suite after local fixture/contract updates: 375 examples, 0 failures, 1 existing pending. This does not establish release readiness by itself.
- Local API and web images were rebuilt and readiness checked. A disposable faculty administrator was created through the web flow; the faculty scope and an extra grant were read back from PostgreSQL, and the disposable account was removed. Browser end-to-end verification of all roles and affected pages remains necessary.
- After rollout verify readiness, sign-in, account creation and saved scope/grant, role restrictions, publication, representative scheduling and transfer flows, and public schedule. Monitor database load: token resolution now reads account authorization state on each authenticated request. Never disclose credentials or tokens in logs.

## Additional local production-readiness work

The following API changes are included in API commits a61bf1c and e0a1b86 on branch codex/day-planner-20261103 and are not included in the earlier source revision above: account deletion audit, serialized account-management authorization checks, self-service password/reset race protection, atomic Redis refresh-token operations, durable account session versions, and a forward migration correcting Excel timestamp defaults. The API tree also has an updated `config/db/structure.sql`. Do not build or deploy the published revisions above as if they contained this work.

The added API migrations are `20261204120000_add_account_session_version.rb` and `20261204130000_fix_excel_file_timestamp_defaults.rb`. The session-version change intentionally invalidates all existing access and refresh tokens at cutover; users must sign in again. Deploy the API and API-backed workers together after applying migrations, and prevent old authentication processes from serving requests across cutover. PostgreSQL session versions govern credential validity; Redis revocation is cleanup for account edits. Password changes roll back if Redis session operations fail. Injected Redis failures verified the password-change 503 and transaction rollback, plus successful account updates with a version increment, audit write and safe warning fields. Redis Cluster compatibility remains unverified.

The latest full suite against the isolated test database and candidate API image reports 375 examples, 0 failures, 1 pending (seed 57154). Earlier failures were resolved by updating stale fixtures/expectations to current contracts while preserving locks, capacity checks, authorization behavior and safe errors. Focused token resolver, schedule, repository, route and optional-auth specs pass. Candidate-image stale-login and refresh/password-change race probes passed. On a separately created disposable PostgreSQL clone, both new migrations were applied, rolled back, and reapplied using the candidate image. The session-version column and migration records disappeared on rollback and returned on reapply; the Excel timestamp defaults remained `CURRENT_TIMESTAMP`, consistent with that migration's intentionally non-reverting `down`. The account row count remained unchanged, and the scratch database was dropped afterward. This verifies a local migration drill, not production backup/restore or cutover. Broader concurrency schedules, coordinated worker compatibility, production migration, and rollback remain gates. The candidate has not replaced the running API service or been published.
