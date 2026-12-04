# DataForge

DataForge is a data integration and versioning project. The FastAPI backend uses PostgreSQL 16 and Alembic. Week 2 adds global accounts, organizations, workspaces, scoped memberships, invitations, and refresh-token families.

## Start the backend

Install Docker with the Compose v2 plugin. Run these commands from the repository root on the first startup.

```sh
cp .env.example .env
docker compose up --build -d --wait
docker compose exec api alembic upgrade head
docker compose exec api alembic current
```

Expect `0003_tenant_lifecycle (head)`. Alembic upgrades both a new database and an existing Step 1 database at `0001_baseline`.

Compose uses a named volume for PostgreSQL. On subsequent starts, keep your existing `.env` and repeat the Compose and migration commands. The sample credentials are for local development. Set your database credentials before the first startup. The API listens on the loopback interface on port 8002 by default. Change `API_PORT` in `.env` if necessary and use the new port in the URLs below.

## Verify the running services

Open [Swagger UI](http://127.0.0.1:8002/docs) to see the available endpoints. Fetch the OpenAPI schema and check both probes from a terminal.

```sh
curl -fsS http://127.0.0.1:8002/openapi.json
curl -fsS http://127.0.0.1:8002/health
curl -fsS http://127.0.0.1:8002/ready
```

`/health` reports `{"status":"ok"}` when the API process responds. Each request to `/ready` executes `SELECT 1` through the application's SQLAlchemy connection. A successful query returns `{"status":"ready"}`. A database connection error returns HTTP 503.

Query the migration record directly in PostgreSQL.

```sh
docker compose exec -T db sh -c 'psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "SELECT current_database(), version_num FROM alembic_version"'
```

With the sample settings the row contains `dataforge` and `0003_tenant_lifecycle`.

## Week 2 relationships

Users can join several organizations and workspaces. The `OrganizationMember` and `WorkspaceMember` bridge tables store a role for each membership. Use `grant_workspace_membership` to check the acting administrator and grant an organization member access to a workspace. The `User.organizations`, `User.workspaces`, and corresponding `members` collections provide read access. With an async session, load collections explicitly, for example with `selectinload(User.workspaces)`.

Each workspace belongs to one organization. PostgreSQL requires each workspace member to belong to its parent organization. Removing an organization membership removes that user's memberships in its workspaces. Workspace permissions require explicit workspace membership, including for organization owners. The permission map is in `backend/app/core/permissions.py`.

Invitations target either an organization or one of its workspaces and carry a role for that scope. Refresh-token rotation stores a digest, links the replacement in the same family, and revokes the family if a replaced token is presented again.

### Tenant lifecycle

Create tenants through `create_organization` and `create_workspace`. Each service creates the resource and its first administrator in the caller's transaction. Membership changes, invitations and account deactivation use the same transaction convention. Call these services inside `async with session.begin()` and use an authenticated user's ID as the actor.

| Action | Who can perform it |
| --- | --- |
| Update an active organization, create a workspace, manage ordinary organization members | Organization owner or admin |
| Manage organization admins and owners, transfer ownership, deactivate or restore an organization | Organization owner |
| Archive or restore a workspace, manage its members | Explicit workspace admin |
| Recover a workspace that has no active admin | Organization owner, appointing an active organization member |

Ownership transfer makes the successor an owner and the transferring owner an admin. Archived workspaces support reads and administrator restoration. Removing a member or deactivating an account requires another active owner or workspace admin wherever the user holds the last such role. Account deactivation also revokes the user's refresh sessions.

Invitations default to seven days and require a verified, matching account email at acceptance. Expiry is evaluated from `expires_at`. Acceptance rechecks the inviter's current authority. A workspace invite requires an existing organization membership. Pass a fresh session to `rotate_refresh_token` and `logout_refresh_token`, which commit their own transactions. New refresh families have a configurable absolute lifetime of 30 days by default.

### Upgrading existing data

Migration `0003_tenant_lifecycle` creates a unique index over `lower(btrim(email))`. If existing accounts share that value, PostgreSQL rolls the migration back. Reconcile the affected identities before retrying. Existing users receive the migration time as their first recorded creation timestamp. Existing token families keep the latest expiration already issued to that family as their absolute deadline.

Older accepted invitations can have unknown acceptance details. PostgreSQL enforces complete acceptance details for new writes. On a database with legacy accepted invitations, validate `ck_invitation_acceptance` after those records have been reconciled from reliable history.

### Integration tests

Run these commands against a migrated test database. The lifecycle tests use independent transactions for concurrent requests and remove their own fixtures.

```sh
docker compose exec -T api python - < backend/tests/test_tenant_models.py
docker compose exec -T api python - < backend/tests/test_tenant_lifecycle.py
```

## Build behind a TLS-inspecting proxy

If the build reports a certificate verification error and your Linux host trusts the proxy through its system CA bundle, run this build from the repository root before the startup commands. This was the extra build command used in the cloud workspace. BuildKit mounts the bundle for the dependency installation step.

```sh
docker build --secret id=pip_ca,src=/etc/ssl/certs/ca-certificates.crt -t dataforge-api ./backend
```

## Stop the services

```sh
docker compose down
```

The database volume persists between runs.
