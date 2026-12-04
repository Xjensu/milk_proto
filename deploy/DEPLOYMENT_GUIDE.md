# Milk Schedule deployment guide

> **Release candidate, 2026-12-04:** the React administrator and scoped access changes are running locally as workstation images, not published release images. The API hardening is committed and pushed in API commits `a61bf1c` and `e0a1b86`; these changes are not included in the older published release selectors described below. The API suite passes: 375 examples, 0 failures and 1 pending. Local API and web candidate images were built from the pushed source and passed a paired readiness smoke check, with the API-backed outbox worker reaching healthy status. Injected Redis failures, candidate-image login/refresh races, and an isolated migration upgrade/rollback/reapply drill have also been checked. The candidates have not replaced the running services or been published. Production rollout still requires publishing a coordinated image set, production backup and restore verification, staged cutover, and a production-ready rollback rehearsal. See [the release handoff](RELEASE_HANDOFF_2026-12-04.md) for exact source revisions, local image IDs, migration sequence and remaining gates.

This guide covers only two routine operations: a fresh installation and an update that keeps the existing database, files, credentials and project settings. Use the infrastructure repository and its `deploy/bin/compose.sh` wrapper so local Compose overrides are loaded consistently.

## 1. Fresh installation

Use a new checkout and a unique `COMPOSE_PROJECT_NAME`. This path initializes an empty database and storage. Do not use it to update an installation whose data must be kept.

### Requirements and checkout

Use a Linux server with Docker Engine, Docker Compose plugin, Git, Python 3, `iproute2` and `iptables`. The host firewall setup expects Docker's iptables backend and `DOCKER-USER` chain. Ensure ports 80 and 9000 are available on the intended interfaces.

```bash
git clone --branch main <infrastructure-repository-url> milk_schedule
cd milk_schedule
cp .env.example .env.local
```

Create private credentials and edit `.env.local`. Keep the default internal service hostnames (`db`, `redis`, `minio`, `api_geteway`, `scheduler`). Set a unique project name, administrator email/password, browser origin, and network settings for this host. Do not reuse credentials with an old database volume.

The image fields are the release selectors. Use the versions currently recorded in `.env.example`, and confirm the complete list before continuing:

```bash
grep -E '^(COMPOSE_PROJECT_NAME|IMAGE_TAG|WEB_IMAGE|API_IMAGE|EDGE_IMAGE|MINIO_INIT_IMAGE|EXCEL_IMAGE)=' .env.local
python3 deploy/bin/prepare-discovery.py
sudo ./deploy/bin/compose.sh config --quiet
sudo ./deploy/bin/compose.sh config --services
sudo ./deploy/bin/compose.sh config --images
sudo ./deploy/bin/compose.sh pull
```

If the registry requires authentication, run `sudo docker login` interactively, then repeat the pull. Do not put registry credentials in `.env.local` or in this guide.

### Start storage and initialize the database

```bash
sudo ./deploy/bin/compose.sh up -d --no-build --wait --wait-timeout 180 db redis minio scheduler
sudo ./deploy/bin/compose.sh up -d --no-build minio_init
init_id=$(sudo ./deploy/bin/compose.sh ps -a -q minio_init)
test -n "$init_id" && test "$(sudo docker wait "$init_id")" = 0
sudo ./deploy/bin/db.sh migrate
sudo ./deploy/bin/db.sh seed
sudo ./deploy/bin/db.sh version
```

`minio_init` is a one-shot job and should exit with status 0. Seeding creates the initial administrator and shared lookup rows; it does not populate university schedules or groups.

### Start the application and host integration

```bash
sudo ./deploy/bin/compose.sh up -d --no-build --wait --wait-timeout 300
sudo python3 deploy/bin/install-project-firewall.py
sudo python3 deploy/bin/install-recovery.py
sudo python3 deploy/bin/install-signature-refresh.py
sudo ./deploy/bin/compose.sh ps -a
sudo ./deploy/bin/compose.sh exec -T api_geteway curl -fsS http://127.0.0.1:2300/readyz
sudo ./deploy/bin/compose.sh exec -T schedule_web curl -fsS http://127.0.0.1:3000/readyz
curl -fsS -o /dev/null -w 'HTTP %{http_code}\n' http://localhost/
```

Both readiness endpoints should succeed and the public route should return HTTP 200. Inspect `sudo ./deploy/bin/compose.sh logs --tail=100` if any service is unhealthy. Complete administrator sign-in using `SEED_ADMIN_EMAIL` and `SEED_ADMIN_PASSWORD` from the private configuration.

## 2. Update an existing installation

This path preserves the current Compose project name, `.env.local`, secrets, named volumes and files. This repository does not provide a verified production backup/restore procedure for PostgreSQL or MinIO. Before changing application images, use the production operator's documented procedure, record where the backup is stored and how required credentials or encryption keys are recovered, and verify restoration in an isolated environment. The release-specific backup gate and limitations are tracked in [`RELEASE_HANDOFF_2026-12-04.md`](RELEASE_HANDOFF_2026-12-04.md). Do not treat a plain `mc mirror` copy as a complete MinIO recovery point when object versions or metadata must be preserved. Never run `down -v`, `docker volume prune`, database reset or global Docker prune during an update.

### Fetch configuration and select images

```bash
git fetch origin
git switch main
git pull --ff-only origin main
```

Edit the existing `.env.local`; it is private and is not replaced by Git. These are the exact base image selector values in this workstation's `.env.local`:

```dotenv
IMAGE_TAG=2026-10-12-1
WEB_IMAGE=xjensu/table-bsut-by:2026-11-06-cross-course-streams-1
API_IMAGE=xjensu/table-api:2026-11-06-cross-course-streams-1
EXCEL_IMAGE=xjensu/excel-processor:2026-11-03-planner-groups-compact-1
EDGE_IMAGE=xjensu/table-edge:2026-10-28-1
MINIO_INIT_IMAGE=xjensu/table-minio-init:2026-10-17-1
```

`IMAGE_TAG` selects the scheduler image `xjensu/table-scheduler:2026-10-12-1`. The local workstation also has `.excel-upload.compose.yml`, which overrides the effective web/API selections:

```yaml
schedule_web: xjensu/table-bsut-by:2026-11-06-cross-course-streams-1
api_geteway and API-backed workers: xjensu/table-api:2026-11-06-cross-course-streams-1
excel_processor: xjensu/excel-processor:2026-11-03-planner-groups-compact-1
```

In this local checkout, the workstation override maps `api_geteway`, `ops_console`, `outbox_relay`, `media_sanitizer`, `notice_export_worker`, and `schedule_generation_worker` to the same API image. These are the images running locally after applying the group-funding release. Other runtime images: `xjensu/table-edge:2026-10-28-1`, `xjensu/table-minio-init:2026-10-17-1`, `xjensu/table-scheduler:2026-10-12-1`, `pgrouting/pgrouting:15-3.5-develop`, `redis:7-alpine`, `xjensu/table-minio@sha256:a1a8bd4ac40ad7881a245bab97323e18f971e4d4cba2c2007ec1bedd21cbaba2`, and `clamav/clamav@sha256:ebec5bc138401b36ae987caa1a3fa3c3b2a21ed3d51f0bfa5852825e663e67b0`.

Current application commits: frontend `f9bf032` (cross-course stream groups and workload editing), API `e2c135a` (faculty data for studying-group selection), and Excel processor `f41ac02`. Rails and API use `2026-11-06-cross-course-streams-1`; Excel remains `xjensu/excel-processor:2026-11-03-planner-groups-compact-1`. The scheduler remains `xjensu/table-scheduler:2026-10-12-1`; edge and MinIO initialization remain at their existing tags. This release adds no new database migration. The preceding group-funding release introduced `20261105120000_add_group_funding_basis`; use the migration instructions below only if the installed schema predates that release. The API image includes `postgresql-client` for PostgreSQL command-line operations.

For a future update, replace a selector only when that component's image changed: `WEB_IMAGE` for Rails, `API_IMAGE` for API and its workers, `EXCEL_IMAGE` for the workbook processor, `EDGE_IMAGE` for Nginx, `MINIO_INIT_IMAGE` for storage initialization, or `IMAGE_TAG` when the shared scheduler/base tag changes. Use the exact published tag from that update. Do not set every component to one shared tag. If `.excel-upload.compose.yml` exists, update its corresponding `image:` entries too or remove the workstation override after confirming the published images contain the required fixes. Production checkouts should not use workstation-only image overrides.

Review changes before pulling:

```bash
sudo ./deploy/bin/compose.sh config --quiet
sudo ./deploy/bin/compose.sh config --images
sudo ./deploy/bin/compose.sh pull
```

### Check schema migration status before restarting services

This speciality-search release has no new schema migration. If the installation is already on the preceding group-funding release, continue without a migration. For older databases, back up the database and object storage, then migrate before starting the new API. The migration adds `student_groups.funding_basis`, defaults it to `free`, and constrains values to `free` or `paid`. `db.sh` uses the selected API image and its migration wrapper.

```bash
sudo ./deploy/bin/db.sh migrate
sudo ./deploy/bin/db.sh version
```

Confirm the reported current schema version is `20261105120000_add_group_funding_basis`. Do not run seeds or reset data during an update.

### Recreate only changed services

For a web/API release, start with API, confirm it is ready, then recreate Rails and API-backed workers. Recreate the Excel processor only when `EXCEL_IMAGE` changed. Do not recreate storage or database services unless the release explicitly requires it.

```bash
sudo ./deploy/bin/compose.sh up -d --no-deps --wait --wait-timeout 180 api_geteway
sudo ./deploy/bin/compose.sh exec -T api_geteway curl -fsS http://127.0.0.1:2300/readyz
sudo ./deploy/bin/compose.sh up -d --no-deps --wait --wait-timeout 180 schedule_web
sudo ./deploy/bin/compose.sh up -d --no-deps --wait --wait-timeout 300 \
  schedule_generation_worker outbox_relay media_sanitizer notice_export_worker
```

If the Excel image changed:

```bash
sudo ./deploy/bin/compose.sh up -d --no-deps --wait --wait-timeout 180 excel_processor
```

For releases without a schema migration, skip the migration step and do not run seeds or reset data as part of an image update.

### Verify and roll back

```bash
sudo ./deploy/bin/compose.sh ps -a
sudo ./deploy/bin/compose.sh exec -T api_geteway curl -fsS http://127.0.0.1:2300/readyz
sudo ./deploy/bin/compose.sh exec -T schedule_web curl -fsS http://127.0.0.1:3000/readyz
curl -fsS -o /dev/null -w 'HTTP %{http_code}\n' http://localhost/
sudo ./deploy/bin/compose.sh logs --tail=100 api_geteway schedule_web
```

If readiness fails, restore the previous image tag values in `.env.local` (and any active local override), pull those tags, and recreate the affected services using the same commands. Keep the project name and volumes unchanged. Do not restore a database backup unless a migration/data change requires it.

## Operational notes

- Keep `.env.local`, generated network configuration and credentials private. Plain Compose configuration may expand secrets.
- Use `sudo docker system df` and `sudo docker buildx du` to inspect disk use. `sudo docker builder prune --all --force` clears build cache only; it can slow future builds. Never add `--volumes` to prune commands for routine cleanup.
- `docker compose down` stops/removes project containers and networks; adding `-v` also removes data volumes and is destructive.
- Check `sudo ./deploy/bin/compose.sh logs --tail=100 <service>` and health/readiness before changing firewall, database or antivirus settings.
