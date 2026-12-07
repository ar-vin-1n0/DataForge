# Studio API contracts

From `backend/`, run `python -m app.export_openapi`. From `frontend/`, run `npm run generate` to refresh TypeScript definitions. CI compares both generated files to the checked-in versions.

| Operation | Contract |
| --- | --- |
| Onboarding | POST `/api/v1/users/me/onboarding` with mode, organization and workspace. A user lock makes retries converge on the original workspace. |
| Effective grants | GET `/api/v1/workspaces/{id}/permissions` or `/api/v1/organizations/{id}/permissions`. |
| Search and overview | GET `/search?q=…` and `/overview` under the workspace. |
| Preview a file | POST multipart data to workspace `/datasets/upload-preview`. It parses up to the existing import limits, returns the first 20 rows and lists workbook worksheets. The optional sheet name applies to preview, import and background import. |
| Transform preview | POST the normal transformation body to dataset `/transformations/preview`. It evaluates the same steps and limits as execution. It returns up to 25 rows and the full output row count. |
| Edit a record | PATCH with `data` and `expected` containing the original JSON row. A concurrent change returns 409. Earlier API clients may omit the conditional check. |
| Bulk edit or delete | POST dataset `/record-batch` with action, an optional edit payload and 1–100 original record IDs and values. Conflicts roll back the entire batch. |
| Restore deleted records | GET dataset `/record-trash` and POST `/record-trash/{id}/restore`. The original ID is preserved. The current schema must accept the row. |
| Private draft download | GET dataset `/draft/export?format=csv`, `xlsx` or `json`. It uses the same spreadsheet protections as a published export. |
| Personal library | Workspace `/library/favorites` and `/library/recent` return only accessible datasets for the signed-in user. Dataset views store per-user search and sort settings. |
| In-app preferences | PUT a list of muted categories to `/api/v1/users/me/muted-alerts`. Preference changes apply to future notifications. |

Access tokens stay in memory. On a protected request returning 401, the client makes one refresh attempt, reads the current CSRF cookie, and retries once. Web Locks serialize rotations across supported browser tabs. Error messages retain FastAPI validation field names. OAuth2 clients and the existing authentication API remain compatible.
