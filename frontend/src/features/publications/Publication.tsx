import { useState } from "react";
import { Panel, Collection, useAction, Table } from "../../components/ui";
import ActionForm from "../../components/ActionForm";
import { api } from "../../api/client";
import { useStudio } from "../../app/context";
export default function Publication({ path }: { path: string }) {
  const { can, user } = useStudio(),
    a = useAction(),
    [key, set] = useState(""),
    [review, inspect] = useState<any>(null);
  return (
    <>
      <Panel title="Dataset reviews">
        {can("dataset:update") && (
          <ActionForm
            label="Submit for review"
            submit={() => api(path + "/reviews", "POST")}
          />
        )}
        <Collection
          path={path + "/reviews"}
          fields={["created_at", "status", "comment", "version"]}
          action={(r) => (
            <button
              onClick={() =>
                a.run(
                  async () => inspect(await api(path + "/reviews/" + r.id)),
                  "",
                )
              }
            >
              Inspect
            </button>
          )}
        />
        {review && (
          <>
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
            <h3>Submitted records</h3>
            <Table
              rows={review.records.map((r: any) => r.data)}
              fields={Object.keys(review.columns)}
            />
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
                    await api(
                      path + "/reviews/" + review.id + "/decision",
                      "POST",
                      v,
                    );
                    inspect(null);
                  }}
                />
              )}
          </>
        )}
      </Panel>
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
              fields={["status", "attempts", "http_status", "next_attempt"]}
            />
          </Panel>
        </>
      )}
      {a.feedback}
    </>
  );
}
