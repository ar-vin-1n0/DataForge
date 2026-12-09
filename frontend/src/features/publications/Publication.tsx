import { useState, useMemo } from "react";
import {
  Panel,
  Collection,
  useAction,
  useData,
  ErrorText,
  Table,
  Pager,
} from "../../components/ui";
import ActionForm from "../../components/ActionForm";
import { download, api, queryClient } from "../../api/client";
import { useStudio } from "../../app/context";
export default function Publication({
  path,
  reviewId,
  latestVersion,
}: {
  path: string;
  reviewId: string | null;
  latestVersion?: number;
}) {
  const { can, user } = useStudio(),
    a = useAction(),
    [key, set] = useState(""),
    [sample, showSample] = useState(false),
    [inspected, inspect] = useState<string | null>(null);
  const id = inspected ?? reviewId;
  const detail = useData(path + "/reviews/" + id, !!id),
    review = detail.data;
  const previous = review?.version ? review.version - 1 : latestVersion;
  const baseline = useData(
    path + "/versions/" + previous,
    !!review && !!previous && ["pending", "approved"].includes(review.status),
  );
  const requestExample =
    'curl -H "X-API-Key: $DATAFORGE_API_KEY" "' +
    location.origin +
    "/api/v1/published/datasets/" +
    path.split("/").pop() +
    "/records?version=" +
    latestVersion +
    '&limit=1"';
  return (
    <>
      <Panel title="Dataset reviews">
        <Collection
          path={path + "/reviews"}
          fields={["created_at", "status", "comment", "version"]}
          action={(r) => <button onClick={() => inspect(r.id)}>Inspect</button>}
        />
        <ErrorText error={detail.error || baseline.error} />
        {review && (
          <>
            {["approved", "pending"].includes(review.status) &&
              (!previous || baseline.data) && (
                <>
                  <h3>Proposed field changes</h3>
                  <ChangeList
                    key={review.id}
                    before={baseline.data?.records}
                    after={review.records}
                  />
                </>
              )}
            {can("dataset:publish") &&
              review.requested_by !== user.id &&
              review.status === "pending" && (
                <ActionForm
                  label="Submit decision"
                  fields={[
                    {
                      key: "decision",
                      label: "Decision",
                      options: ["approve", "reject"],
                    },
                    { key: "comment", label: "Comment", optional: true },
                  ]}
                  submit={async (v) => {
                    try {
                      await api(
                        path + "/reviews/" + review.id + "/decision",
                        "POST",
                        v,
                      );
                    } finally {
                      await queryClient.invalidateQueries();
                    }
                    inspect(null);
                  }}
                />
              )}
            <h3>Review discussion</h3>
            <Collection
              path={path + "/reviews/" + review.id + "/comments"}
              fields={["created_at", "body", "author_id"]}
            />
            {can("dataset:update") && (
              <ActionForm
                label="Add comment"
                fields={[{ key: "body", label: "Review comment" }]}
                submit={(v) =>
                  api(path + "/reviews/" + review.id + "/comments", "POST", v)
                }
              />
            )}
            <details>
              <summary>Submitted records</summary>
              <Table
                rows={review.records.map((r: any) => r.data)}
                fields={Object.keys(review.columns)}
              />
            </details>
          </>
        )}
      </Panel>
      <Panel title="Download published versions">
        <Collection
          path={path + "/versions"}
          fields={["version", "created_at"]}
          action={(v) => (
            <div className="row">
              {" "}
              {["csv", "json", "xlsx"].map((f) => (
                <button
                  key={f}
                  onClick={() =>
                    a.run(
                      () =>
                        download(
                          path +
                            "/versions/" +
                            v.version +
                            "/export?format=" +
                            f,
                          "version-" + v.version + "." + f,
                        ),
                      "Downloaded",
                    )
                  }
                >
                  {f.toUpperCase()}
                </button>
              ))}
            </div>
          )}
        />
      </Panel>
      {latestVersion && (
        <Panel title="Published dataset API">
          <p>Live version {latestVersion} · records:read</p>
          <pre>{requestExample}</pre>
          <button
            onClick={() =>
              a.run(
                () => navigator.clipboard.writeText(requestExample),
                "Request copied",
              )
            }
          >
            Copy request
          </button>
          <details onToggle={(e) => showSample(e.currentTarget.open)}>
            <summary>Sample response</summary>
            {sample && <SampleResponse path={path} version={latestVersion} />}
          </details>
        </Panel>
      )}
      {can("dataset:publish") && (
        <>
          <Panel title="Scoped API keys">
            <ActionForm
              label="Issue API key"
              fields={[
                { key: "name", label: "Application name" },
                {
                  key: "scope",
                  label: "Scope",
                  options: ["records:read", "exports:read"],
                },
                {
                  key: "lifetime_days",
                  label: "Lifetime in days",
                  type: "number",
                  initial: "30",
                  min: 1,
                  max: 365,
                },
              ]}
              submit={async ({ scope, ...v }) =>
                set(
                  (
                    await api(path + "/api-keys", "POST", {
                      ...v,
                      scopes: [scope],
                    })
                  ).key,
                )
              }
            />
            {key && (
              <div className="notice">
                <b>Copy this key now</b>
                <code>{key}</code>
                <button onClick={() => set("")}>Dismiss</button>
              </div>
            )}
            <Collection
              path={path + "/api-keys"}
              fields={["name", "scopes", "expires_at", "revoked"]}
              action={(r) =>
                !r.revoked && (
                  <button
                    onClick={() => {
                      if (confirm("Revoke this key?"))
                        void a.run(
                          () => api(path + "/api-keys/" + r.id, "DELETE"),
                          "Key revoked",
                        );
                    }}
                  >
                    Revoke
                  </button>
                )
              }
            />
          </Panel>
          <Panel title="Publication webhooks">
            <ActionForm
              label="Subscribe"
              fields={[
                { key: "destination", label: "Configured destination name" },
              ]}
              submit={(v) => api(path + "/webhooks", "POST", v)}
            />
            <Collection
              path={path + "/webhooks"}
              fields={["destination", "enabled"]}
              action={(r) =>
                r.enabled && (
                  <button
                    onClick={() =>
                      a.run(
                        () => api(path + "/webhooks/" + r.id, "DELETE"),
                        "Disabled",
                      )
                    }
                  >
                    Disable
                  </button>
                )
              }
            />
            <h3>Delivery history</h3>
            <Collection
              path={path + "/webhook-deliveries"}
              fields={[
                "webhook_id",
                "status",
                "attempts",
                "http_status",
                "next_attempt",
              ]}
              action={(r) =>
                r.status === "failed" && (
                  <button
                    onClick={() =>
                      a.run(
                        () =>
                          api(
                            path + "/webhook-deliveries/" + r.id + "/retry",
                            "POST",
                          ),
                        "Delivery queued",
                      )
                    }
                  >
                    Retry delivery
                  </button>
                )
              }
            />
          </Panel>
        </>
      )}
      {a.feedback}
    </>
  );
}

export function ChangeList({
  before,
  after,
}: {
  before?: any[];
  after: any[];
}) {
  const changes = useMemo(
    () => fieldChanges(before ?? [], after),
    [before, after],
  );
  const [page, setPage] = useState(0);
  return (
    <>
      <p>{changes.length} field changes</p>
      <Table
        rows={changes.slice(page * 25, page * 25 + 25)}
        fields={["record", "field", "previous", "proposed"]}
      />
      {changes.length > 25 && (
        <Pager
          page={page}
          set={setPage}
          more={(page + 1) * 25 < changes.length}
        />
      )}
    </>
  );
}

function fieldChanges(before: any[], after: any[]) {
  const old = new Map(before.map((row) => [row.id, row.data]));
  const next = new Map(after.map((row) => [row.id, row.data]));
  const changes = [];
  for (const id of new Set([...old.keys(), ...next.keys()])) {
    const a = old.get(id) ?? {},
      b = next.get(id) ?? {};
    for (const field of new Set([...Object.keys(a), ...Object.keys(b)])) {
      if (JSON.stringify(a[field]) !== JSON.stringify(b[field]))
        changes.push({
          record: b.product_id ?? a.product_id ?? id,
          field,
          previous: a[field],
          proposed: b[field],
        });
    }
  }
  return changes;
}

function SampleResponse({ path, version }: { path: string; version: number }) {
  const snapshot = useData(path + "/versions/" + version);
  return (
    <>
      <ErrorText error={snapshot.error} />
      {snapshot.data && (
        <pre>
          {JSON.stringify(
            {
              dataset_id: snapshot.data.dataset_id,
              version,
              columns: snapshot.data.columns,
              records: snapshot.data.records.slice(0, 1),
              offset: 0,
              limit: 1,
            },
            null,
            2,
          )}
        </pre>
      )}
    </>
  );
}
