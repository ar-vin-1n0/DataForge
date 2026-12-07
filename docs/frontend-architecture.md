# Studio architecture

The React and TypeScript application lives in `frontend/`. Vite serves the local development entry point. The production image builds the bundle once and serves it with Nginx. Both servers proxy `/api/` to FastAPI on the same origin. The original Scalar reference and static pipeline builder are available on the API port.

The signed-in route is `/w/:wid`. The workspace ID in the route selects the workspace, scopes API paths and query keys, and remounts the shell on workspace changes. Signing out clears the in-memory bearer token and the query cache. TanStack Query handles loading, invalidation and polling. The record grid requests 25 rows at a time. Browser search, sorting and pagination use the server.

Guided pipelines and the React Flow canvas serialize the same step definitions. Dragging changes a step’s position. Edges express prerequisites, and a processing step's source identifies its input dataset. Both the client and the API check for dependency cycles. Saving a definition clears its schedule. Existing run snapshots retain the original graph.

## Local development

Use Node 24. Start the Compose backend and apply migrations, then run the following commands.

```sh
cd frontend
npm ci
npm run dev
```

Open the localhost URL printed by Vite. To use another backend port, set `DATAFORGE_API_ORIGIN` in the shell before starting Vite. For deployment, terminate HTTPS at the public origin so browser refresh cookies are sent securely.

## Verification

```sh
cd frontend
npm test
npm run build
npx playwright install chromium
npm run e2e
```

The browser suite expects Studio at `http://localhost:3000` and the Mailpit test inbox at `http://localhost:8025`. Use an isolated development database, Redis and inbox. Tests create fresh users, workspaces and sample records. Set `STUDIO_URL`, `MAILPIT_URL` and optionally `CHROMIUM_PATH` for a different test environment.
