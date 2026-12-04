# Durable session revocation implementation status

Status: implemented and pushed in the API branch; the complete isolated API suite passes. Injected Redis-failure checks verified both password-change rollback and account-update best-effort cleanup. The rebuilt candidate image boots Hanami in test configuration. No production deployment has occurred; auth interleavings, production migration, and rollback remain unverified.

## Current gap

Redis operations keep a token and its index atomic. PostgreSQL session versions now invalidate old access and refresh credentials after account and password changes, so Redis cleanup failure after an account edit does not preserve stale credentials. Remaining concerns are login/reset/refresh interleavings and operational cutover compatibility; Redis and PostgreSQL still do not share one atomic transaction.

## Required invariant

Each account has a server-controlled monotonically increasing session version stored in PostgreSQL. Every access token and every Redis refresh-token record is bound to the version that existed when credentials were verified. Each authenticated request and each refresh compares that version to the active account record and fails closed on absence, mismatch, disabled account, database failure, or malformed data. A role/scope/grant/status change, password reset or password change increments the version in the same PostgreSQL transaction as the mutation. Deleting the account fails the existence check. Revocation in Redis is cleanup, not the authority for correctness.

## Delivery sequence

1. Add a non-null version column with a safe default and backfill via a migration; test on a database upgraded from the prior schema. Protect overflow and forbid clients from setting the value. Avoid a credential hash in JWT claims or audit events.
2. Extend the account model, token claims and `CurrentAccount` fingerprint. Require the version claim; do not silently accept missing versions. Plan a coordinated cutover that deliberately logs out existing sessions and legacy Redis refresh tokens. Update token consumers and test fixtures deliberately.
3. Store account ID and version as a structured Redis value; modify the issue/rotate/revoke scripts to preserve both atomically, reject legacy or malformed values, and keep the account index correct. Ensure fresh sign-in binds to the exact account version whose password was checked; do not reload a newer version and bless an old-password authentication.
4. Increment the version in the same transaction as account access and password mutations, using the existing account management lock. A password change may issue a replacement session for the version it committed; if a concurrent later mutation occurs, the replacement must be rejected rather than inheriting the newer version.
5. Refresh must compare the token's stored version to the database before returning credentials. A concurrent change after the read must still be caught by access-token validation and any subsequent refresh. Revoke replacement tokens on unsuccessful validation. Preserve session single-use behavior.
6. Test real PostgreSQL and Redis interleavings: refresh vs reset, login vs reset, refresh vs disable/re-enable, concurrent privilege changes, Redis unavailable during account mutation, stale access token after password change, legacy session rejection, and successful new login. Check rollback, no secret leakage, and maintenance/mixed-version behavior. Use only an isolated database and unique Redis keys.

## Deployment constraints

Migration must precede updated code, with old and new auth processes prevented from overlapping unless a compatibility strategy is separately proven. All users need to sign in again. No deployment is authorized by this document. Rollback must account for session format and database schema; preserve the database backup and do not reset user data.

## Implemented in the local working tree

The working tree adds migration `20261204120000_add_account_session_version.rb`, requires a positive version on access tokens, stores the version with each structured refresh-token record, and increments it transactionally on administrative account updates and self-service password changes. Access-token resolution compares the claim to the current active database account and fails closed on missing or stale versions. Refresh compares the stored token version with the current account and revokes a replacement on failure. Legacy access and refresh token formats are rejected. Account deletion invalidates access tokens through the account existence check. The version is server-controlled and excluded from public account projections and audit payloads. The migration was applied only to an isolated test database; the running application database and image have not been changed.

## HTTP verification update

Controlled Rack HTTP requests against isolated PostgreSQL and Redis confirmed sign-in 201, initial protected request 200, stale access 401 and stale refresh 401 after a version increment, then fresh sign-in and protected request 201/200. The token resolver suite passed 24 examples; the complete API suite passed 375 examples, 0 failures, 1 pending (latest seed 54850). A password-change Redis failure returned the 503 failure contract and preserved the old password, session version and audit count. An account-update Redis failure left the mutation successful, incremented session version, committed its audit event, and logged only account ID and exception class. Candidate image startup in HANAMI_ENV=test booted Hanami and resolved the password operation. Real login/reset/refresh interleavings remain unverified. The image is not running or published.

## Schema dump inspection

The checked-in `config/db/structure.sql` was regenerated from a disposable database initialized with API and Excel processor migrations, after comparing the schema for removed tables, functions, indexes, triggers, views, and sequences. It was restored into a second disposable database; the recorded checks confirmed the recent API migration history, all 15 Excel migration records, and both corrected Excel timestamp defaults. The old dump was not used because it omitted access-control objects and an API-only dump would omit Excel-owned schema. Disposable verification databases were dropped afterward. A complete production-like fresh-install and rollback rehearsal remains outstanding.

## Cutover constraints and remaining verification

Deploy the updated API and API-backed worker images as a coordinated maintenance cutover: apply migrations first, stop old authentication processes from serving requests, then start the new versions. All users must sign in again because older tokens have no session version. Keep a verified database backup and plan rollback of both schema and code; image-only rollback and mixed old/new processes are not verified. The current Redis deployment is a single Redis service; Redis Cluster compatibility has not been established for the multi-key Lua scripts.

The account update and password-change paths increment the version inside their PostgreSQL transaction. Redis revocation is cleanup after account updates; token validity does not depend on Redis being available. Password changes perform Redis operations before the database commit and return 503 with password/version/audit rollback on failure. Injected checks verified both cases: account update succeeds with a safe warning and committed audit; password change rejects and rolls back. Concurrent login/reset/refresh interleavings, worker compatibility, and production backup/restore and rollback procedures remain to be verified. The candidate image was rebuilt locally and booted under test configuration but has not replaced or restarted the running API.
