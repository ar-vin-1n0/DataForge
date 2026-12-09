# DataForge

DataForge is a data integration and versioning project. The FastAPI backend uses PostgreSQL 16 and Alembic. Week 2 adds global accounts, organizations, workspaces, scoped memberships, invitations, and refresh-token families.

## Start DataForge Studio and the backend

Install Docker with the Compose v2 plugin. Run these commands from the repository root on the first startup.

```sh
cp .env.example .env
printf 'JWT_SECRET=%s\n' "$(openssl rand -hex 32)" >> .env
printf 'OTP_SECRET=%s\n' "$(openssl rand -hex 32)" >> .env
docker compose build
docker compose up -d --wait db redis mailpit
docker compose run --rm api alembic upgrade head
docker compose up -d --wait
docker compose exec api alembic current
```

Open the React studio at [localhost:3000](http://localhost:3000). Register, then get the verification and sign-in codes from the [local Mailpit inbox](http://localhost:8025). The studio includes personal and business onboarding, a spreadsheet editor, quality and transformation tools, publishing, pipeline automation and workspace monitoring.

Expect `0013_identifier (head)`. Alembic upgrades both a new database and an existing Step 1 database at `0001_baseline`.

Compose uses a named volume for PostgreSQL. For an existing installation, keep its JWT secret and add an independently generated `OTP_SECRET` to `.env` before recreating the API container. Existing unverified users can request a verification code with their registered email. On subsequent starts, keep your existing `.env` and repeat the Compose and migration commands. The sample credentials are for local development. Set your database credentials before the first startup. The API listens on the loopback interface on port 8002 by default. Change `API_PORT` in `.env` if necessary and use the new port in the URLs below.

## Verify the running services

Open [Scalar](http://127.0.0.1:8002/scalar) to explore and call the API. Swagger UI is also available at `/docs`. Fetch the OpenAPI schema and check both probes from a terminal.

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

With the sample settings the row contains `dataforge` and `0013_identifier`.

## Authentication API

Send JSON to `/api/v1/auth`. Register with `username`, `email`, and a 12–256 character `password`. With the default settings, registration and password login each return a challenge ID and expiry. Read the emailed code and submit it with the challenge ID as JSON. Successful login confirmation creates a device session.

| Method | Route under `/api/v1/auth` | Credentials | Result |
| --- | --- | --- | --- |
| POST | `/register` | Registration JSON | 201 with signup challenge |
| POST | `/login` | Email and password JSON | Login challenge |
| POST | `/verify-email/request` | Email | Request a fresh signup challenge |
| POST | `/verify-email/confirm` | Challenge ID and OTP | Verified public profile |
| POST | `/login/confirm` | Challenge ID and OTP | Access JWT and refresh/CSRF cookies |
| POST | `/forgot-password` | Email | Generic challenge response |
| POST | `/forgot-password/verify` | Challenge ID and OTP | Single-use reset token |
| POST | `/reset-password` | Reset token and new password | 204, existing devices signed out |
| POST | `/refresh` | Refresh cookie and CSRF header | New JWT and rotated cookies |
| POST | `/logout` | Refresh cookie and CSRF header | 204, current device revoked |
| POST | `/logout-all` | Bearer JWT | 204, all devices revoked |
| GET | `/me` | Bearer JWT | Current user |
| GET | `/sessions` | Bearer JWT | Active devices and session IDs |
| DELETE | `/sessions/{id}` | Bearer JWT | 204, selected device revoked |

Use HTTPS for the browser client and serve it on the API's origin. Keep the access token in memory and send it as `Authorization: Bearer <token>`. The refresh token is a Secure, HttpOnly, SameSite=Strict cookie. For refresh and logout, read the current `__Host-dataforge-csrf` cookie and send its value in `X-CSRF-Token`. Read it again after rotation. Serialize refresh requests in the client because presenting a consumed refresh token revokes that device.

The defaults are 15 minutes for an HS256 access token, seven days for a refresh token, and 30 days for the absolute session lifetime. Passwords use Argon2id. PostgreSQL stores refresh-token hashes and is authoritative for session revocation, including account deactivation. Redis DB 0 caches revoked identifiers and enforces per-minute registration, login and refresh limits. A limit returns 429 with `Retry-After`. When Redis is unavailable those three endpoints return 503. Existing bearer authentication and logout continue using PostgreSQL.

### Email delivery and recovery

Compose captures development email in Mailpit. Open its inbox at `http://127.0.0.1:8025`. The sample sender is `DataForge <notifications@example.com>`. When running the API directly on the host, set `SMTP_HOST` and `SMTP_PORT` to a reachable SMTP listener. For a provider, configure its SMTP host, port, STARTTLS, sender address and credentials in your private environment.

Use `{"challenge_id":"<uuid>","otp":"<emailed code>"}` for confirmation. The defaults allow five attempts per challenge, a 60-second resend cooldown and five sends per address and purpose per hour. Codes and reset tokens expire after five minutes. Password changes invalidate outstanding login and recovery proofs and revoke device sessions. A forgot-password request returns the same response shape for eligible and unknown emails. To finish recovery, submit `{"reset_token":"<token>","new_password":"<new password>"}`.

Signup verification and login OTP are enabled by default through `EMAIL_VERIFICATION_REQUIRED` and `LOGIN_OTP_REQUIRED`. Disabling the former makes registration return a public profile. Disabling the latter makes password login issue a session immediately. Invitation acceptance always requires verified email. If signup email delivery fails after account creation, retry through `/verify-email/request` after the cooldown.

### Collaboration API

Under `/api/v1`, use `/organizations` and `/organizations/{id}/workspaces` to create tenants and workspaces. The creator receives the owner or workspace admin membership in the same transaction. The organization and workspace routes also cover membership changes, archive and restore, ownership transfer, and administrator recovery. Collection endpoints accept `limit` (1–100) and `offset`. Workspace lists accept `archived` and invitation lists accept `status`.

Create an invitation at `POST /invitations` with the organization ID, recipient email and organization role, or with the organization ID, workspace ID and workspace role. The recipient receives a plain-text token to submit to `POST /invitations/accept` while signed in. Use `/users/me` for profile changes and the nested `change-password` and `deactivate` routes for changes requiring the current password. The full request and response schemas are available at `/scalar`.

### Sign in from Scalar with OAuth2

Open `/scalar` and select **Authorize** under **DataForgeOAuth2**. Sign in with a registered DataForge email and password in the authorization window. When prompted again, enter the same email and the emailed login code. Scalar verifies the returned state and exchanges the authorization code using S256 PKCE. You can then call a protected endpoint such as `GET /api/v1/auth/me`.

The registered public client is `dataforge-scalar`. Its callback is `/api/v1/oauth/callback` on the configured public origin. The default Compose origin is `http://127.0.0.1:${API_PORT:-8002}`. If you open the docs at a different origin, set `OAUTH_PUBLIC_ORIGIN` to that exact origin and recreate the API container. Use HTTPS outside loopback development.

`GET /api/v1/oauth/authorize` displays the sign-in and authorization form. `POST /api/v1/oauth/token` accepts the authorization code and verifier as URL-encoded form fields. Codes are single-use and expire in two minutes. The exchange issues a short-lived bearer JWT backed by a revocable device session. Authorize again in Scalar after expiry. The existing JSON login and cookie-based refresh flow remains available to application clients.

Application endpoints live in `backend/app/api/routes/` and are registered in `backend/app/api/router.py`. The Scalar documentation handler lives in `backend/app/main.py`.

### Workspace permissions

Workspace routes depend on `workspace_access(Permission.…)` from `app/api/dependencies.py`. It checks the bearer session and the existing tenant-scoped permission policy. An active organization and explicit workspace membership are required. Archived workspaces allow reads and authorized restoration.

| Action | Viewer | Contributor | Editor | Admin |
| --- | --- | --- | --- | --- |
| View workspace and datasets | Yes | Yes | Yes | Yes |
| Edit an existing draft | — | — | Yes | Yes |
| Publish a dataset | — | — | — | Yes |
| Manage workspace members | — | — | — | Yes |

`GET /api/v1/workspaces/{workspace_id}` uses the view permission. `POST /api/v1/workspaces/{workspace_id}/members` accepts a `user_id` and `role` and uses the member-management permission. Draft editing and publishing use `DATASET_UPDATE` and `DATASET_PUBLISH` when dataset routes are added.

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

For the complete HTTP and service suite, install `backend/requirements-test.txt` in a Python 3.12 virtual environment. Point the backend settings at a test PostgreSQL database and a reachable Redis instance. From `backend/`, run:

```sh
alembic upgrade head
python -m unittest discover -s tests -v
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

## Data ingestion

Apply `alembic upgrade head` and open the **ingestion** routes in Scalar. All paths below are relative to `/api/v1/workspaces/{workspace_id}/datasets`.

| Operation | Endpoint |
| --- | --- |
| Create or list datasets | POST or GET at the collection root |
| Read or delete a dataset | GET or DELETE `/{dataset_id}` |
| Import a file into a new dataset | POST `/uploads`, multipart fields `name` and `file` |
| Import a configured connector into a new dataset | POST `/connectors`, JSON body `{"connector":"inventory"}` |
| List successful imports or download an original | GET `/uploads` or `/uploads/{upload_id}/file` |
| Preview draft rows | GET `/{dataset_id}/preview?limit=20` |
| List or add columns | GET or POST `/{dataset_id}/columns` |
| Rename, change type, or remove a column | PUT or DELETE `/{dataset_id}/columns/{column_id}` |
| Search and page through drafts | GET `/{dataset_id}/records?q=pear&sort=quantity&descending=true&limit=20&offset=0` |
| Add, read, patch or remove a draft | POST `/{dataset_id}/records`, GET/PATCH/DELETE `/{dataset_id}/records/{record_id}` |

Use UTF-8 CSV with a header, the first worksheet of an XLSX workbook with a header, or a JSON array of objects. Each import accepts up to 5 MiB, 10,000 rows, 256 columns and 250,000 cells. Integer, number, boolean, text and JSON columns are inferred across the rows. Missing fields and nulls are allowed. JSON preserves nested values. To edit a draft, send only changed fields inside `{"data":{"quantity":4}}`. Changing a column type validates existing values. Renaming or removing a column updates draft keys in the same transaction.

Viewers can read workspace datasets and download sources. Contributors can also import or create datasets, editors can change columns and records, and admins can delete datasets. Archived workspaces allow reads. Original files and connector snapshots are private PostgreSQL binary values, committed alongside the dataset, JSONB drafts and import history. Deleting a dataset removes its rows, columns, source and history.

### Connector configuration

Set `INGESTION_CONNECTORS` in the API environment to a JSON object keyed by workspace UUID, then recreate the API service. Configure a named HTTPS GET endpoint returning a JSON array, or a PostgreSQL table or view using a read-only database account. REST sources can supply static request headers. Configure credentials in the private environment.

```json
{
  "00000000-0000-0000-0000-000000000001": {
    "inventory": {"type":"rest","url":"https://inventory.example.com/items"},
    "orders": {"type":"postgres","dsn":"postgresql://reader@db.example.com/shop","schema":"public","table":"orders"}
  }
}
```

A connector imports one response or table snapshot per request. The API accepts a configured connector name. The configured source determines the destination host and database query.

## Validate, transform and publish a dataset

Use these routes under `/api/v1/workspaces/{workspace_id}/datasets/{dataset_id}`. Workspace editors and admins can configure rules, generate reports and transform drafts. Admins can publish snapshots. Workspace readers can inspect reports, transformation history and snapshots.

1. **Detect invalid records.** Optionally POST `{"kind":"min","column":"quantity","value":0}` to `/validation/rules`. Supported rules are required, unique, min, max and one_of. List rules with GET, replace one with PUT or delete one at `/validation/rules/{rule_id}`. POST `/validation/reports` to scan the current draft. Built-in checks find duplicate rows, missing or blank values, unexpected columns and incompatible types. All occurrences of a duplicate are reported. The report counts affected records once and counts each issue by category.
2. **Inspect and correct.** GET `/validation/reports/{report_id}/invalid-records` for a paginated list of captured row values, record IDs and reasons. Edit a record using its existing draft PATCH endpoint. Run another report to measure the result. Previous reports retain the values observed during their run.
3. **Transform.** POST an ordered list of steps to `/transformations`. A successful request returns an `output_dataset_id` for a new editable dataset with its own validation rules. Failed steps roll back the operation. GET `/transformations` on the input dataset to retrieve saved configurations and output IDs.

```json
{
  "name": "Clean inventory",
  "steps": [
    {"op":"fill","column":"quantity","value":0},
    {"op":"convert","column":"quantity","kind":"integer"},
    {"op":"deduplicate","keys":["sku"]},
    {"op":"calculate","left":"quantity","right":"unit_price","operator":"multiply","output":"value"}
  ]
}
```

Scalar documents each step's parameters. Rename and remove operate on columns. Filter retains rows matching a JSON value. Deduplication retains the first row per key or complete record. Merge appends rows with matching schemas. Inner and left joins require a second dataset in the same workspace and prefix conflicting right-side names with `right_`. Aggregation supports count of non-null values, sum and mean by one group column. Calculations support arithmetic on two columns. Processing accepts up to 10,000 input records per dataset and 32 steps per request.

4. **Publish.** Use the output dataset ID and POST `/snapshots`. GET `/snapshots/{version}` to read the published column definitions and records, or GET `/snapshots` for version history. Draft edits leave published versions intact. Publishing is an explicit admin decision and does not require a passing quality report. Dataset deletion also deletes its snapshots and quality reports.

## Background processing

Apply `alembic upgrade head` and start the Compose API, worker and scheduler. The worker consumes Celery messages from Redis DB 1 via `CELERY_BROKER_URL`. The scheduler runs recovery every minute. PostgreSQL stores job inputs, status, attempts, logs and result IDs. Broker messages carry the job ID.

Under `/api/v1/workspaces/{workspace_id}/jobs`, POST to one of these paths to enqueue work. Each returns HTTP 202 and a job ID.

| Path | Input | Successful result ID |
| --- | --- | --- |
| `/imports` | Multipart dataset name and CSV, XLSX or JSON file | Upload |
| `/connectors` | JSON with a managed `connector_id` | Upload |
| `/validation` | JSON with `dataset_id` | Quality report |
| `/transform` | JSON with `dataset_id` and a `pipeline` containing the output name and steps | Transformation |

GET the jobs collection for paginated execution history, `/{job_id}` for progress and `/{job_id}/logs` for attempt and stage details. Workspace admins can POST to `/{job_id}/cancel`. Cancellation prevents pending results from committing. Running operations observe cancellation at processing checkpoints. The worker rechecks workspace permissions before processing.

The scheduler redispatches unfinished jobs. A PostgreSQL transaction lock permits one active worker per job. Output and successful status commit together. Transient failures and interrupted attempts can be retried up to three attempts in total. Invalid inputs fail immediately. A hard worker timeout is ten minutes.

Workspace admins manage named connector bindings with GET/POST on `/api/v1/workspaces/{workspace_id}/connectors` and PUT/DELETE on `/{connector_id}`. For example, submit `{"name":"Inventory feed","source":"inventory"}` to bind the operator-configured source named `inventory` in that workspace's `INGESTION_CONNECTORS` entry. Endpoints and credentials live in the private worker environment. Existing synchronous import, validation and transformation endpoints remain available.

## Dataset version control

Use these routes under `/api/v1/workspaces/{workspace_id}/datasets/{dataset_id}`.

| Method and path | Result |
| --- | --- |
| POST or GET `/versions` | Publish a numbered version or list version history |
| GET `/versions/{number}` | Read the published schema and rows |
| GET `/versions/compare?before=1&after=2` | Added, removed and modified record IDs plus schema changes |
| POST `/versions/{number}/restore` | Replace the current draft with the selected schema and original record IDs |
| GET `/state` | Report whether the draft matches the latest publication |
| GET `/lineage` | Trace transformation, merge and join inputs recursively |
| GET `/changes` | List draft row, column, publication and restore events grouped by transaction and operation |

Publishing requires dataset publish permission. Restoration requires edit permission and discards current draft edits. A restored draft can be published as the next version. Existing snapshot URLs and version numbers remain valid. Database triggers protect published rows from edits and populate version records for both publication routes. Dataset deletion retains its existing cascade behavior. Migration 0008 backfills existing publications and transformation lineage. Transaction-level change tracking begins when the migration is applied.

## Review and publish

Use the dataset routes under `/api/v1/workspaces/{workspace_id}/datasets/{dataset_id}`. An editor or admin submits the draft with POST `/reviews`. The first submission enables reviewed publishing for that dataset. Subsequent submissions supersede any pending review. Datasets that have never entered review support direct admin publication through the existing versions and snapshots routes.

Readers can list reviews and inspect the exact schema and rows at GET `/reviews/{review_id}`. A different workspace admin posts `{"decision":"approve","comment":"Ready for customers"}` or `{"decision":"reject","comment":"Correct the missing IDs"}` to `/reviews/{review_id}/decision`. Approval publishes the reviewed draft in one transaction with its publication event and pending deliveries. If the draft changed, submit it again. Existing published versions remain available during review.

## Connect an external application

1. An admin creates a dataset key with POST `/api-keys` on the dataset route. Example body: `{"name":"Inventory app","scopes":["records:read","exports:read"],"lifetime_days":30}`. Copy the returned `key` into the application's secret store. DataForge stores its digest. GET `/api-keys` lists metadata and DELETE `/api-keys/{key_id}` revokes access.
2. Send the key in the `X-API-Key` header to the external API. GET `/api/v1/published/datasets/{dataset_id}/records` returns the published schema, numbered version and records. Use the version returned on the first page for subsequent requests. Pages use stable record-ID order, `limit` (1–100) and `offset`. Authorization runs before each cache lookup.
3. GET `/api/v1/published/datasets/{dataset_id}/export?version=1&format=xlsx` downloads the chosen publication with the export scope. Choose `csv`, `xlsx` or `json`. Omitting the version selects the latest publication. Authenticated workspace readers can also GET `/versions/{version}/export?format=csv` on the dataset route. JSON preserves nested values and types. Spreadsheet downloads serialize nested values as JSON text and protect formula-like text.

```sh
curl --fail-with-body -H "X-API-Key: $DATAFORGE_API_KEY" \
  "$DATAFORGE_ORIGIN/api/v1/published/datasets/$DATASET_ID/records?version=1&limit=100&offset=0"
```

### Publication webhooks

Set `WEBHOOK_DESTINATIONS` in the private API and worker environments. It is a JSON object keyed by workspace UUID, then destination name. Each destination contains an HTTPS `url` and independently generated `secret` of at least 32 characters. An admin subscribes a dataset with POST `/webhooks` and body `{"destination":"inventory-app"}`. GET `/webhooks` lists subscriptions, DELETE `/webhooks/{hook_id}` disables delivery, and GET `/webhook-deliveries` shows attempts and HTTP status.

The existing Celery scheduler checks pending deliveries every 15 seconds. A publication emits a `dataset.published` event with `id`, `dataset_id` and `version`. The receiver can use that version and its own dataset key to fetch the published records. Delivery is at least once. Deduplicate by event ID (`Idempotency-Key`) and return a 2xx response after accepting the event. Failed deliveries retry with exponential backoff for up to six attempts.

Verify `X-DataForge-Signature` against `sha256=` followed by the hex HMAC-SHA256 of the timestamp header, a period, and the raw request body, using the shared destination secret. Compare in constant time and reject stale timestamps. The webhook URL and signing secret stay in the deployment environment.

## Automate a workspace pipeline

1. Apply migration `0010_automation` with the startup commands above. Run the API, Celery worker and Celery Beat scheduler.
2. Open `/pipeline-builder`, enter your workspace ID and access token, and load the workspace. Add a dataset or connector as the first step. Select its output as the source for a validation, transformation or review step. Additional prerequisites let one step wait for several branches.
3. Save and run the pipeline. Run history shows its trigger, attempt, job ID and step outputs. Use the job endpoint to inspect logs or cancel an active run. A validation gate with invalid rows blocks downstream steps and alerts the workspace. Independent branches can finish. The run then appears as `blocked`.
4. Choose a weekly UTC time to automate the saved pipeline. Editing its definition clears the schedule. Save a new schedule to authorize the updated workflow. Runs already queued retain their original definitions.
5. End a publishing workflow with a review step. A different workspace admin approves the submitted draft using the review endpoint. Approval publishes the version and queues deliveries to subscribed external applications.

The REST endpoints use the prefix `/api/v1/workspaces/{workspace_id}`. For example, POST this definition to `/pipelines` after substituting your dataset UUID. Then POST to `/pipelines/{id}/runs` for a background run. Set `max_attempts` from 1 to 5 to bound retries.

```json
{
  "name": "Supplier quality review",
  "max_attempts": 3,
  "steps": [
    {"key": "supplier", "operation": {"kind": "dataset", "dataset_id": "81d2ea74-4df5-4b55-b87b-6df6e5d13245"}},
    {"key": "quality", "operation": {"kind": "validate", "source": "supplier", "stop_on_invalid": true}},
    {"key": "review", "operation": {"kind": "review", "source": "quality"}}
  ]
}
```

For Monday at 09:00 UTC, PUT `{"weekday":0,"hour":9,"minute":0}` to `/pipelines/{id}/schedule`. Beat checks due schedules every 30 seconds. After downtime, a missed schedule produces one catch-up run. Workers check the triggering user's permissions again at execution time.

### Monitor a workspace

GET `/notifications?unread=true` returns the signed-in user's unread alerts. POST to `/notifications/{id}/read` to mark one as read. Workspace admins can inspect `/audit` for individual events and `/statistics` for cumulative activity, including rows imported, validation results, pipeline runs, job outcomes and published versions. Counters start when the migration is deployed.


## Studio guides

- [User workflows](docs/user-workflows.md)
- [Frontend architecture and test commands](docs/frontend-architecture.md)
- [API contracts](docs/api-contracts.md)
- [Permission matrix](docs/permission-matrix.md)
- [Design system](docs/design-system.md)
