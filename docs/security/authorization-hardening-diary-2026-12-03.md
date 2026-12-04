# Authorization hardening diary — 2026-12-03

Scope: local repository only. No external targets or active attacks.

## Initial repository review

- Existing API supports multiple roles and faculty/kafedra scopes, but permission grants are not modeled separately.
- Admin account listing allows faculty and kafedra admins; account create/update policies allow limited non-super-admin account management, contrary to the agreed rule that only super_admin assigns roles and access areas.
- The shared API authorizer allows all admin roles to read all resources; schedule writes are also granted to scoped kafedra admins.
- Schedule publication currently shares the generation-run update action and requires the run requester, so preparation and approval are not separated.
- Admin audit logs record successful writes, but the database does not prevent later edits/deletes. Account changes also need before/after evidence.
- Existing working tree contains unrelated, pre-existing changes. Those are preserved.

## Implementation log

- Added a normalized permission-grant model for global reference editing and area-scoped schedule publication.
- Added account audit events and database append-only guards for both new and existing audit logs.
