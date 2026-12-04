# Журнал внедрения авторизации и разграничения доступа

Дата работы: 2026-12-03
Область: локальный репозиторий `apps/api_geteway` и `apps/schedule_web`; внешние системы не проверялись.

## Решения, согласованные с владельцем продукта

- Сохраняются роли `super_admin`, `faculty_admin`, `kafedra_admin`, `scheduler`, `teacher`, `student`; аккаунт может иметь несколько ролей.
- Роли и области управления назначает только `super_admin`.
- Планировщик работает с университетским расписанием, черновиками/генерацией и пожеланиями; справочники и публикация требуют отдельных полномочий.
- Публикация расписания оформляется отдельным разрешением с областями университет/факультет/кафедра; выдает его только `super_admin`.
- Отдельное `references.manage` даёт редактирование глобальных справочников и выдается только `super_admin`.
- Кафедральный администратор меняет нагрузку своей кафедры и может связать её с группой любого факультета, не меняя саму группу и расписание.
- Администратор кафедры может создавать профиль преподавателя и членство только в своей кафедре. Прочие членства требуют отдельного подтверждения.
- Внешний преподаватель может быть назначен на нагрузку отдельной операцией; это не меняет его профиль или членства.
- Пожелания разбирают `scheduler` и `super_admin`; жёсткие ограничения меняют уполномоченные администраторы в своей области.
- Публично доступны опубликованное расписание и публичные справочники.
- Действия над несколькими факультетами проверяются по каждому затронутому владельцу; публикация допускается только в полном объёме покрытой разрешением области.
- Журнал изменений должен быть append-only и содержать автора, время, объект, старое и новое значения.

## Хронология

### 2026-12-03 — проверка исходных изменений

- Сверены API authorizer/policy/scope resolver, создание и редактирование аккаунтов, JWT claims, Rails-форма аккаунтов, навигация и миграция.
- Обнаружено, что `references.manage` было включено для структурных сущностей (`faculties`, `kafedras`, `specialities`, `student_groups`). Это превышало согласованный смысл отдельной роли менеджера справочников.
- Обнаружено, что операция создания аккаунта проверяла наличие actor id, но не проверяла его полномочия внутри операции. Обновление проверяло переданный из HTTP слой `actor_role`, что хуже независимой проверки полномочий.
- Проверено, что Rails account editor уже отправляет многоролевой набор и отдельные scoped permission grants; API токен включает роли, области и grants.
- Проверено, что таблицы аудита имеют запрет UPDATE/DELETE, но прежняя связь audit log с аккаунтом использует `ON DELETE SET NULL`, конфликтующий с неизменяемостью и способный блокировать удаление аккаунта. Требуется сохранить ссылку на автора, запретив удаление учётной записи с аудиторскими событиями.
- Проверено, что общий audit hook пишет события успешных записей, но `before_data` пока заполняется не всеми update-обработчиками. Это останется отдельным явно обозначенным ограничением, если безопасное сквозное исправление не укладывается в текущую работу.

### Изменения в этом проходе

- Уточнён глобальный список редактируемых справочников: организационная структура и группы остаются вне `references.manage`.
- Исправлены устаревшие комментарии policy, утверждавшие, что все чтения открыты всем административным ролям и что кафедра не может создавать/удалять собственную нагрузку.
- Create/update account operations дополнительно проверяют действующего `super_admin` по аккаунту в базе.
- В scope resolver добавлен явный JSON parser для обработки сохранённого предложения генерации расписания.

## Проверки и результаты

Будут дописаны по мере выполнения; фактические команды, результаты и известные ограничения внесу перед итоговым отчётом.

### 2026-12-04 — implementation and verification

- Added capability grants for `references.manage` and scoped `schedule.publish`; only super-admin account operations can add/change them.
- Restricted `references.manage` to static catalogs. Faculty/kafedra/speciality/group structure is outside that permission; groups remain read-only for workload selection.
- Replaced broad admin read access with role-specific checks: scheduler university reads, faculty/kafedra scope checks, public catalog reads, and schedule-publisher reads limited to granted scope. Wishes are readable/updateable only by scheduler or super-admin.
- Kept workload ownership on the owning kafedra, including when its workload references a group at another faculty. Changed teaching assignment ownership to the load requirement, enabling an auditable cross-kafedra teacher assignment without granting rights over the teacher profile/membership.
- Kafedra teacher provisioning now requires one or more explicit memberships, and every new membership must be inside the acting account's scope.
- Added validation that role scopes and permission grant scopes refer to real faculties/kafedras. Account creation/update also verifies an active super-admin from the database inside the operation.
- Added immediate token invalidation on account disablement or any role/scope/grant/teacher-link/password-change mismatch by checking current account state before accepting each JWT.
- Added account role/grant snapshots to `security_audit_events`; added before/after snapshots to the common admin write audit hook. Database triggers reject updates/deletes to both audit tables. Actor UUID history is retained even if the account is later deleted.
- Updated account management UI to show grants and select multiple faculty and kafedra areas; filtered navigation and static reference editor routes according to grants and combined roles.
- Focused API specs cover scoped reads, wish review, catalog grants, scoped publication, cross-kafedra appointment, and unassigned teacher denial. The rebuilt API image includes RSpec; the focused authorization suite passes (95 examples, 0 failures).
- Frontend checks passed: typecheck, lint, production build. Rails checks passed: Ruby syntax for touched controllers and `rails test` (1 run, 3 assertions). API Ruby syntax checks passed. `git diff --check` passed.
- The initial implementation pass did not apply a migration. In the predeployment follow-up, the scoped-permission/audit migration was applied to the local `milk_schedule` database and to a separate local `milk_schedule_test` database; the new migration and audit triggers were verified.

## Remaining considerations

- Token verification now reads the account from PostgreSQL on every authenticated request. This closes stale-token authorization windows but increases database reads; measure it under production-like traffic and consider a versioned authorization cache only if it preserves immediate invalidation.
- At this checkpoint, the API runtime image did not include the `spec/` tree. The predeployment follow-up mounted specs read-only and ran the focused authorization suite successfully; the full suite still has unresolved failures listed below.
- The append-only guarantee is enforced by database triggers against application-level UPDATE/DELETE. A database owner/superuser can still remove or disable those triggers; stronger tamper evidence would require a separately controlled audit sink.
- Some custom multi-row operations may produce operation-level audit records without a complete row-by-row before/after diff. Audit hooks capture ordinary single-row updates/deletes and account grant changes; review specialized bulk operations separately before treating their logs as a full forensic ledger.
- Applied the agreed shared-ownership rule to a single shared record and a single proposal row: one matching owner scope is sufficient. Collection filters spanning multiple independently owned IDs require every returned owner to be in scope; each independently changed batch row is checked separately.


### 2026-12-04 — role-specific admin pages and local predeployment

- Added scheduler read-only navigation to workload and teachers. Those pages now present view-only state to schedulers; workload create/assignment controls remain disabled for them, while wish review remains available only to scheduler and super-admin.
- Made presenter permissions derive from the complete role set. A mixed-role account receives the union of its allowed page capabilities rather than behavior based on one role string.
- Limited kafedra administrator teacher profile editing to the permitted reference fields; name/identity fields and kafedra memberships remain outside their edit scope. Faculty/super-admin identity and membership capabilities remain distinct.
- Split schedule draft editing from publication in page bootstrap. Proposal editing/cancel controls require planner capability; selection and publication controls require the separate publish grant. Publisher-only schedule pages show their read/publication boundary. API scope checks remain authoritative for each selected row.
- Updated the authorization test doubles to model the resolver's optional multi-owner lookup and added explicit cases: multi-row writes fail when any affected owner is outside scope and pass only when every affected row is in scope.
- Built local API and web images from this workspace. Applied the migration to the local development DB, created/migrated the isolated test DB, and recreated only `api_geteway` and `schedule_web`. Both health checks report ready.
- Frontend typecheck, lint and production build pass. Rails tests pass (1 run / 3 assertions); touched Rails files pass Ruby syntax checks. Focused API authorization RSpec passes (95 examples / 0 failures). Full API suite is not green (368 examples / 81 failures / 1 pending); failures include old scheduling-context fixtures missing newly required fields and pre-existing action setup failures.
- No external system was contacted. The deployment script was not run; this follow-up refreshed the local Docker stack only.


### 2026-12-04 — local admin sign-in recovery

- Investigated recent `/session` attempts. The API and web services were healthy; the API recorded `invalid_credentials`. The configured local `milk_schedule` database had zero account rows, so there was no principal to authenticate.
- Found the bootstrap super-admin seed did not write the new required `roles` array. With the migrated database constraint, fresh account seeding failed. Updated the seed to create `roles: ["super_admin"]`.
- Rebuilt the API image and ran the documented idempotent seed. It created the configured admin using values from the private local environment and inserted only missing default time slots/week types. No existing schedule rows were changed; no password/token was printed.
- Verified API sign-in returns HTTP 201 with both tokens, then verified the Rails `/session` flow returns HTTP 303 to `/admin/schedule`. API and web readiness checks are healthy.

### 2026-12-04: account creation recovery

The account form submitted faculty scopes twice and did not correctly parse indexed permission grants. The failure page also constructed its React bootstrap before setting the error message. Removed the duplicate faculty control name, normalized submitted scopes, parsed indexed grants, restored visible error feedback and loading state, and documented the password requirements in the form. The API deduplicates creation scopes and distinguishes scope constraint errors from duplicate email. Local web and API images were rebuilt; a disposable faculty administrator was created through the web endpoint with one faculty scope and one catalog permission, confirmed in the database, then removed. Frontend lint, typecheck, build, Ruby syntax and diff checks passed. The original 422 response body was not retained, so its precise validation cause cannot be established from logs.
