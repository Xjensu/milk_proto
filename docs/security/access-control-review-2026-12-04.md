# Access control implementation and security review

Date: 2026-12-04
Scope: local repository only — `apps/api_geteway` and `apps/schedule_web`. No external targets were contacted or tested.

## Implemented authorization model

The application retains its six existing roles: `super_admin`, `faculty_admin`, `kafedra_admin`, `scheduler`, `teacher`, and `student`. Accounts can hold multiple roles; effective permissions are evaluated from the union of the assigned roles and separately granted capabilities. Faculty and kafedra scopes remain separate from roles.

Two additional capabilities are stored as scoped grants:

- `references.manage`: university-wide editing of static catalogs such as rooms, buildings, subjects, posts, titles, degrees, activity types, time slots, and week types. It also covers room availability constraints because the current data model has no faculty/kafedra owner for a room.
- `schedule.publish`: publication of a proposed schedule at university, faculty, or kafedra scope.

Only an active super-administrator can create accounts or update their roles, scopes, and grants. The web controller checks this for user experience, while the API action and the underlying create/update operations independently verify the actor against the account record. Scope and grant IDs are checked against existing faculty/kafedra records before persistence.

## Security gaps addressed

| Risk | Change |
|---|---|
| A hidden menu item could be bypassed by calling the API directly | API authorization remains the enforcement point; writes use a default-deny policy matrix and scope-aware ownership checks. The account API is super-admin-only. |
| A faculty/kafedra admin could access unrelated teacher/workload records through guessed IDs or unscoped list routes | Scoped read checks now resolve object ownership and reject empty/unscoped ownership. Reassignment checks validate destination ownership. Public catalog reads are a separate explicit allowlist. |
| A record shared by several areas could be inaccessible to an administrator who owns one of them, or a multi-ID query could leak other areas | A shared single record is allowed when one owner is in scope, matching the agreed rule. Collection reads spanning multiple IDs require all resolved owners to be in scope; batch writes check every independently changed row. |
| A reference manager could gain structural control over faculties, kafedras, specialities, or groups | The global reference grant is limited to static catalog resources. Organizational structure remains controlled by super-admin/faculty-level policy. Groups are readable for workload selection but not editable through this grant. |
| A kafedra admin could mutate timetable rows | Kafedra admin is not a schedule writer. Kafedra write access is tied to the owning kafedra's workload and teacher constraints. |
| Workload could not use a group from another faculty | Workload authorization follows the owning kafedra. Cross-faculty group references remain valid while the group record itself stays read-only. |
| A cross-kafedra appointment could accidentally confer profile or membership rights | Teaching assignment ownership follows the load requirement, not the teacher's membership. The teacher membership remains an identity reference; the appointment is logged as a separate write. Profile and membership operations keep their own scope checks. |
| Kafedra admin could create an orphan teacher profile | Scoped teacher creation now requires explicit kafedra assignment(s), and each assignment must belong to the creator's scope. Other memberships require a separate authorized operation. |
| Faculty admins could review private teacher wishes | Wish read/update is limited to scheduler and super-admin; teachers continue to submit through the self-service endpoint. |
| Publication could be confused with schedule editing | Publication has a separate grant. A publisher can read schedule rows/proposals in the granted scope, but that grant does not authorize schedule writes. Every selected proposal row must have at least one owner in the grant scope; rows outside scope are not publishable. |
| Role/scope/grant changes could leave stale JWT rights active | Token resolution verifies that the account remains active and that the JWT's roles, scopes, grants, teacher link, and password-change state still match the database. A mismatch rejects the token immediately. |
| Account scope or grant IDs could refer to missing organizational data | Create/update validates referenced faculty/kafedra records before writing. Database constraints remain an additional integrity boundary. |
| Audit rows could be altered or deleted through normal SQL paths | Added database triggers blocking UPDATE/DELETE on existing admin audit logs and the new account security audit table. Account create/update logs actor, timestamp, object, and before/after public state including roles/scopes/grants. The common write hook captures before/after snapshots for ordinary admin row updates/deletes. |
| Combining roles could accidentally hide or erase a user's teacher access | Navigation and role checks use the complete role set; self-service remains available alongside additional scoped permissions. |

## Verification

- React frontend `typecheck`: passed.
- React frontend `lint`: passed.
- React production `build`: passed.
- Rails touched-file Ruby syntax checks: passed.
- Rails test command: passed, 1 run / 3 assertions.
- API Ruby syntax checks: passed.
- Focused API authorization RSpec: passed, 95 examples / 0 failures. Full API RSpec: 368 examples / 81 failures / 1 pending; the failures are in the wider scheduling/action test set and need separate investigation.
- `git diff --check`: passed.
- Local migration applied to both development and isolated test databases; verified the new migration version and audit triggers.

## Deployment and remaining limitations

1. Run API database migrations before deploying application code; it now reads `account_permission_grants` and writes `security_audit_events` during authenticated requests.
2. Install the API test bundle and run `bundle exec rspec spec/lib/api_geteway/auth spec/slices/admin/authorization` before release.
3. Token resolution now performs a database lookup for each authenticated request. Monitor database load after deployment.
4. Audit triggers protect against application-level mutation, but a database owner/superuser can still disable triggers. A separate append-only external sink or signed hash chain would strengthen tamper evidence.
5. Ordinary single-row writes and account access changes carry before/after snapshots. Some specialized bulk/custom operations may log only an operation-level or primary-row snapshot; review those separately before relying on the log as a complete row-by-row forensic record.
6. Room availability is university-wide in the current schema. Only `super_admin` or a user explicitly granted `references.manage` can change it; `scheduler` can read it. A narrower faculty/kafedra rule requires adding ownership for rooms/availability records to the data model first.


## Role-by-role page and operation rules

| Role/capability | Pages and permitted actions | Business-logic boundary
|---|---|---|
| `super_admin` | All admin pages; roles, access scopes, grants, global catalogs, timetable, accounts and exceptional recovery operations. | Full university authority. Only this role can grant permissions or assign administrator scopes.
| `faculty_admin` | Schedule, aggregate schedule, calendar, workload and teachers within assigned faculties; edit faculty timetable, workload, identity fields allowed by API and faculty memberships. | Every read and write is checked against faculty ownership. A group chosen for workload can be read across the university, but editing that group is a separate capability.
| `kafedra_admin` | Workload and teachers in assigned kafedras; create/edit own workload and assignments, constraints, permitted teacher reference fields, and create teacher profile plus own-kafedra membership. No timetable editing. | Workload stays owned by the kafedra even when it references a group at another faculty. Cross-kafedra teacher selection is an audited teaching assignment; it does not grant profile or membership access.
| `scheduler` | University schedule, generation/draft editing, conflict inspection, wish review, plus read-only workload and teacher pages. No catalog edits or publication without a separate grant. | Scheduler operations are schedule-tier actions. Workload/teacher routes are exposed for planning, but server policy keeps them read-only.
| `teacher` | Personal teacher cabinet and self-service actions only; can coexist with an admin role. | Self-service is tied to the token's teacher identity. Additional admin roles add only their scoped admin capabilities; they do not change self-service object ownership.
| `student` / anonymous | Published schedule and public catalogs. | No drafts, unpublished recommendations, wishes, account data or admin mutations.
| `references.manage` | Global static catalog editing and room availability administration. | Separate grant, issued only by super-admin. It does not grant account, structural organization, timetable, workload, or teacher-profile rights.
| `schedule.publish` | Publish selected proposals only at the assigned university/faculty/kafedra scope. | Does not grant schedule drafting/editing. Backend checks each selected proposal's owner and rejects out-of-scope writes; UI hides publication controls when the grant is absent.

## How these boundaries improve business logic and security

The design separates **who a person is**, **what action they may take**, and **which academic area owns the data**. This avoids using broad administrator roles as a shortcut for unrelated powers. Page navigation communicates those boundaries, but the API repeats authorization on each read and mutation, so URL guessing or handcrafted requests do not rely on hidden buttons for protection.

Ownership rules preserve real institutional workflows: kafedra administrators can build their own load from any university group; a scheduler can coordinate a timetable across faculties; a faculty admin may cover all kafedras under its assigned faculty; a publisher can publish only the selected rows covered by its grant. Cross-department teaching is recorded as a separate appointment so it cannot silently rewrite HR membership or teacher profile data.

Multi-role accounts combine capabilities deliberately. UI bootstraps and presenters now evaluate all roles for page access and editing flags. Server-side authorization remains the final decision and validates every independently owned item in a batch. Stale tokens are rejected as soon as role/scope/grant state changes. Account changes and administrative mutations write audit evidence protected against application-level update/delete.

## Predeployment verification update (2026-12-04)

- Local migration `20261203160000_add_scoped_permission_grants.rb` applied; confirmed in `schema_migrations`. Local development and isolated test databases are separate.
- Confirmed database triggers blocking update/delete on `audit_logs` and `security_audit_events`.
- API authorization specs: 95 examples, 0 failures, including multi-row scope behavior.
- Full API RSpec suite: 368 examples, 81 failures, 1 pending. The full legacy suite has failures outside the focused authorization specs, including outdated scheduler fixtures that omit newly required context fields and action setup errors. Treat the full suite as a predeployment blocker to resolve in its own scoped task; no unrelated tests were edited to suppress it.
- React `typecheck`, `lint` and production build passed. Rails tests passed (1 run / 3 assertions); touched Ruby files passed syntax checks; `git diff --check` passed.
- Rebuilt local API/web Docker images and recreated local API/web services; both `/readyz` endpoints report healthy. No remote deployment command was run.

## Remaining issues and controls

- Full API test suite remains red as noted above.
- JWT resolution checks PostgreSQL account state on every request; monitor query load.
- Database owner can disable triggers; independent tamper-resistant storage would strengthen audit integrity.
- Some specialized bulk operations may not provide a complete per-row before/after audit diff.
- Room availability is university-wide until the schema provides room ownership.


## Sign-in recovery note (local development)

A follow-up login report showed the API and web were healthy but the configured local database had no account rows, so login correctly returned `invalid_credentials`. The multi-role migration also made `roles` mandatory, while the bootstrap seed still inserted only the legacy `role`. The seed now writes both `role` and `roles: ["super_admin"]`. The documented local seed created the bootstrap account from private `.env.local` values; it did not print or change the configured password. API authentication returned 201 with a token pair, and the Rails login flow returned 303 to the admin schedule. The seed adds only missing default time slots/week types and leaves existing schedule records untouched.
