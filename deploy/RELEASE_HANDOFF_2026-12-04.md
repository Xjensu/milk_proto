# Deployment handoff: admin workspace and access control

Status: source commits pushed; images have not been published and no production deployment has been performed. The full API suite is failing (see release gate below).

## Exact source revisions

| Component | Repository / branch | Commit |
| --- | --- | --- |
| Web (Rails and React) | `Xjensu/milk_schedule_frontend`, `codex/admin-react-redesign-v2-2026-12-02` | `f033dda1099ed312adc608f96b8f0571decd83d1` |
| API and API-backed workers | `Xjensu/milk_schedule_api`, `codex/day-planner-20261103` | `540e14ff6bf3c00ef4f9632c8f970040d9f04add` |

These are independent repositories, not submodules. Build each image using its own repository root as the Docker build context, after checking out and verifying the exact revision. The web Dockerfile builds React and precompiles Rails assets. Build and publish the intended platform, tag uniquely, record registry digests and verify the remote manifests. Local tags `milk-web:multi-roles-local` and `milk-api:multi-roles-local` are workstation-only and are not published release tags.

## Functional changes

- Multi-role accounts; faculty and department scopes; separate `references.manage` and `schedule.publish` grants. API checks authorization and scope per request, validates account grants, and rejects stale tokens after access changes.
- Role-aware navigation and admin actions, account creation and feedback fixes, and an append-protected security audit table plus audit triggers. Application database credentials need the privileges required by the migrations; normal application access should not own or bypass audit protections. Database owners can still disable triggers.
- Schedule grid and lesson transfers, including drag and drop, cancellation/restoration and optional teacher/room assignments; calendar periods, week parity, holiday makeup dates, conflict and restriction handling; improvements to workload, teacher cabinet, reservations and public schedule display.
- The authorization review and role matrix are in `docs/security/access-control-review-2026-12-04.md`. Some specialized bulk operations do not provide complete per-row before/after audit records.

## Database and update sequence

Back up the existing PostgreSQL database and object storage, confirm restore procedure, and determine the current migration version. This release adds the following API migrations; apply every pending migration in order using the new API image:

1. `20261126120000_create_week_parity_overrides.rb`
2. `20261130120000_create_week_parity_anchors.rb`
3. `20261201120000_add_cancelled_destination_to_event_transfers.rb`
4. `20261201130000_add_holiday_makeup_date.rb`
5. `20261201140000_add_dated_assignment_overrides.rb`
6. `20261203120000_allow_empty_transfer_teachers.rb`
7. `20261203150000_add_account_roles.rb` (backfills `roles` from the existing `role`)
8. `20261203160000_add_scoped_permission_grants.rb` (grants and security audit)

Check migration history rather than assuming the installation starts at the previous release. Coordinate a maintenance window or otherwise prevent old and new application processes from accepting writes during schema and service cutover; backward compatibility of mixed versions has not been verified. Select the published API image, then use `deploy/bin/db.sh migrate` and `deploy/bin/db.sh version` per `deploy/DEPLOYMENT_GUIDE.md`; verify all expected migration records. Start the new API and check readiness, then recreate the web service and all services using `API_IMAGE`, including generation, outbox, media, notice workers and ops console as appropriate. Confirm effective images with `deploy/bin/compose.sh config --images`: local compose overrides can supersede `.env.local` selectors. Keep the existing project name, volumes and unrelated component image versions.

Do not seed an existing production database. For a new installation only, the seed creates the initial administrator using private `SEED_ADMIN_EMAIL` and `SEED_ADMIN_PASSWORD`; the password must be at least 20 characters. Never copy workstation `.env.local`, generated tokens or credentials into a release. Use existing production secret management and application settings; no newly required runtime secret is established by this change. Verify the deployed values and service discovery according to the existing runbook without logging secrets.

Plan rollback together with the database backup: rolling back images alone after these schema and audit changes has not been validated. Do not reset the database or remove volumes.

## Release gate and verification

- React lint, typecheck and production build passed; Rails tests: 1 run, 3 assertions; focused API authorization specs: 95 examples, 0 failures. Ruby syntax and Git whitespace checks passed.
- Full API suite: 368 examples, 81 failures, 1 pending. Investigate and resolve these failures before production deployment; the local checks do not establish full release readiness.
- Local API and web images were rebuilt and readiness checked. A disposable faculty administrator was created through the web flow; the faculty scope and an extra grant were read back from PostgreSQL, and the disposable account was removed. Browser end-to-end verification of all roles and affected pages remains necessary.
- After rollout verify readiness, sign-in, account creation and saved scope/grant, role restrictions, publication, representative scheduling and transfer flows, and public schedule. Monitor database load: token resolution now reads account authorization state on each authenticated request. Never disclose credentials or tokens in logs.
