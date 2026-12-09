import { useState } from "react";
import { useNavigate, Link, useSearchParams } from "react-router-dom";
import { useStudio } from "../../app/context";
import { api } from "../../api/client";
import {
  Panel,
  Collection,
  useData,
  useAction,
  Table,
  ErrorText,
  Empty,
} from "../../components/ui";
import ActionForm from "../../components/ActionForm";
import Settings from "../preferences/AppearanceSettings";
import Team from "../organizations/Team";
import Templates from "../templates/TemplateGalleryPage";
export default function Operations({
  page,
  title,
}: {
  page: string;
  title: string;
}) {
  const { ws, root, can } = useStudio(),
    [params, setParams] = useSearchParams(),
    [unread, filter] = useState(false);
  const a = useAction(),
    stats = useData<Record<string, number>>(
      root + "/statistics",
      page === "monitoring" && can("workspace:update"),
    );
  const selected = params.get("job"),
    reference = params.get("run");
  const run = useData(
    root + "/pipelines/runs/" + reference,
    page === "jobs" && !!reference,
    true,
  );
  const job = run.data?.job_id ?? selected;
  const nav = useNavigate(),
    status = useData(root + "/jobs/" + job, !!job && page === "jobs", true);
  const dataset = params.get("dataset"),
    destinationPath = root + "/datasets/" + dataset;
  const base = "/w/" + ws.id;
  return (
    <>
      <div className="crumb">Workspace / {title}</div>
      <h1>{title}</h1>
      {page === "jobs" ? (
        <>
          {reference && (
            <Panel title="Run detail">
              <ErrorText error={run.error} />
              {run.data && (
                <>
                  <p>
                    {run.data.definition.name} · {run.data.status} · Attempt{" "}
                    {run.data.attempt}
                  </p>
                  <Link to={base + "/pipelines/" + run.data.pipeline_id}>
                    Open pipeline definition
                  </Link>
                  {["blocked", "failed"].includes(run.data.status) &&
                    can("pipeline:execute") && (
                      <button
                        disabled={a.busy}
                        onClick={() => {
                          if (
                            confirm(
                              "Start a new run using the current pipeline definition?",
                            )
                          )
                            void a.run(async () => {
                              const next = await api(
                                root +
                                  "/pipelines/" +
                                  run.data.pipeline_id +
                                  "/runs",
                                "POST",
                              );
                              setParams({ run: next.id });
                            }, "Run queued");
                        }}
                      >
                        Run pipeline again
                      </button>
                    )}
                  {run.data.attention_step && (
                    <p>
                      Step requiring attention: {run.data.attention_step}.{" "}
                      {run.data.affected_dataset_id && (
                        <Link
                          to={
                            base +
                            "/datasets/" +
                            run.data.affected_dataset_id +
                            "?tab=Quality" +
                            (run.data.outputs[run.data.attention_step]
                              ?.report_id
                              ? "&report=" +
                                run.data.outputs[run.data.attention_step]
                                  .report_id
                              : "")
                          }
                        >
                          Inspect affected dataset
                        </Link>
                      )}
                    </p>
                  )}
                  {run.data.error && <p role="alert">{run.data.error}</p>}
                  {run.data.definition.steps.map((step: any) => (
                    <details
                      key={step.key}
                      open={step.key === run.data.attention_step}
                    >
                      <summary>
                        {step.key} ·{" "}
                        {run.data.outputs[step.key]?.status ||
                          (step.key === run.data.attention_step
                            ? "failed"
                            : "No recorded output")}
                      </summary>
                      <h3>Input and settings</h3>
                      <pre>{JSON.stringify(step.operation, null, 2)}</pre>
                      <h3>Output</h3>
                      <pre>
                        {JSON.stringify(
                          run.data.outputs[step.key] ?? null,
                          null,
                          2,
                        )}
                      </pre>
                    </details>
                  ))}
                </>
              )}
            </Panel>
          )}
          <Panel title="Execution history">
            <Collection
              path={root + "/jobs"}
              poll
              fields={["kind", "status", "progress", "attempt", "created_at"]}
              action={(r) => (
                <div className="row">
                  <button
                    onClick={() =>
                      setParams(
                        r.kind === "pipeline" ? { run: r.id } : { job: r.id },
                      )
                    }
                  >
                    Logs
                  </button>
                  {r.status === "succeeded" &&
                    r.result_id &&
                    ["file", "connector"].includes(r.kind) && (
                      <Link to={base + "/datasets?history=1"}>View import</Link>
                    )}
                  {can("job:cancel") &&
                    ["queued", "running"].includes(r.status) && (
                      <button
                        onClick={() =>
                          a.run(
                            () =>
                              api(root + "/jobs/" + r.id + "/cancel", "POST"),
                            "Cancellation requested",
                          )
                        }
                      >
                        Cancel
                      </button>
                    )}
                </div>
              )}
            />
          </Panel>
          {job && (
            <Panel title="Execution log">
              <p>
                {status.data?.kind} · {status.data?.status} ·{" "}
                {status.data?.progress}%
              </p>
              <Collection
                key={job}
                path={root + "/jobs/" + job + "/logs"}
                poll
                fields={["created_at", "attempt", "message"]}
              />
            </Panel>
          )}
        </>
      ) : page === "templates" ? (
        <Templates />
      ) : page === "settings" ? (
        <Settings />
      ) : page === "team" ? (
        <Team />
      ) : page === "notifications" ? (
        <Panel title="Notifications">
          <label>
            <input
              type="checkbox"
              checked={unread}
              onChange={(e) => filter(e.target.checked)}
            />{" "}
            Unread only
          </label>
          <Collection
            key={String(unread)}
            poll
            path={root + "/notifications?unread=" + unread}
            fields={["kind", "message", "created_at", "is_read"]}
            action={(r) => (
              <>
                {" "}
                {r.kind.startsWith("pipeline.") && (
                  <Link to={base + "/jobs?run=" + r.resource_id}>
                    Inspect run
                  </Link>
                )}
                {["quality.invalid", "review.pending"].includes(r.kind) && (
                  <button
                    onClick={() =>
                      a.run(
                        async () =>
                          nav(
                            base +
                              (
                                await api(
                                  root + "/notifications/" + r.id + "/target",
                                )
                              ).path,
                          ),
                        "",
                      )
                    }
                  >
                    Open{" "}
                    {r.kind === "review.pending" ? "review" : "quality report"}
                  </button>
                )}
                {r.kind.startsWith("job.") && (
                  <Link to={base + "/jobs?job=" + r.resource_id}>
                    Inspect job
                  </Link>
                )}
                {!r.is_read && (
                  <button
                    onClick={() =>
                      a.run(
                        () =>
                          api(
                            root + "/notifications/" + r.id + "/read",
                            "POST",
                          ),
                        "Marked as read",
                      )
                    }
                  >
                    Mark read
                  </button>
                )}
              </>
            )}
          />
        </Panel>
      ) : page === "monitoring" ? (
        can("workspace:update") ? (
          <>
            <Panel title="Workspace usage">
              <ErrorText error={stats.error} />
              <Table
                rows={Object.entries(stats.data || {}).map(
                  ([metric, count]) => ({ metric, count }),
                )}
                fields={["metric", "count"]}
              />
            </Panel>
            <Panel title="Audit history">
              <Collection
                path={root + "/audit"}
                fields={["created_at", "action", "actor_id", "resource_id"]}
              />
            </Panel>
          </>
        ) : (
          <Empty>Administrator permission required</Empty>
        )
      ) : page === "integrations" ? (
        <>
          <Panel title="Source connectors">
            {can("workspace:update") && (
              <ActionForm
                label="Add connector"
                fields={[
                  { key: "name", label: "Connector name" },
                  { key: "source", label: "Server-configured source name" },
                ]}
                submit={(v) => api(root + "/connectors", "POST", v)}
              />
            )}
            <Collection
              path={root + "/connectors"}
              fields={["name", "source"]}
              action={(r) => (
                <div className="row">
                  {can("dataset:create") && (
                    <button
                      onClick={() =>
                        a.run(
                          () =>
                            api(root + "/jobs/connectors", "POST", {
                              connector_id: r.id,
                            }),
                          "Import queued",
                        )
                      }
                    >
                      Import
                    </button>
                  )}
                  <button onClick={() => setParams({ connector: r.id })}>
                    Import history
                  </button>
                  {can("workspace:update") && (
                    <button
                      onClick={() => {
                        if (confirm("Remove this connector?"))
                          void a.run(
                            () => api(root + "/connectors/" + r.id, "DELETE"),
                            "Removed",
                          );
                      }}
                    >
                      Remove
                    </button>
                  )}
                </div>
              )}
            />
          </Panel>
          {params.get("connector") && (
            <Panel title="Connector attempts">
              <Collection
                path={root + "/jobs?connector_id=" + params.get("connector")}
                fields={["created_at", "status", "attempt"]}
                action={(r) => (
                  <Link to={base + "/jobs?job=" + r.id}>Inspect import</Link>
                )}
              />
            </Panel>
          )}
          <Panel title="Published dataset integrations">
            <Collection
              path={root + "/datasets"}
              fields={["name"]}
              action={(r) => (
                <div className="row">
                  <Link to={base + "/datasets/" + r.id + "?tab=Publishing"}>
                    Publish &amp; connect
                  </Link>
                  {can("dataset:publish") && (
                    <button onClick={() => setParams({ dataset: r.id })}>
                      Inspect destinations
                    </button>
                  )}
                </div>
              )}
            />
            {dataset && can("dataset:publish") && (
              <>
                <h3>Webhook destinations</h3>
                <Collection
                  key={dataset + "hooks"}
                  path={destinationPath + "/webhooks"}
                  fields={["id", "destination", "enabled"]}
                />
                <h3>Delivery history</h3>
                <Collection
                  key={dataset + "deliveries"}
                  path={destinationPath + "/webhook-deliveries"}
                  poll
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
                        disabled={a.busy}
                        onClick={() =>
                          a.run(
                            () =>
                              api(
                                destinationPath +
                                  "/webhook-deliveries/" +
                                  r.id +
                                  "/retry",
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
              </>
            )}
          </Panel>
        </>
      ) : (
        <Panel title="Workspace guide">
          {[
            [
              "Getting started",
              "Import a file or choose a sample in Templates. Open its Records tab to inspect and edit the draft.",
            ],
            [
              "Quality and cleaning",
              "Run validation in Quality. Inspect the flagged records, then preview a transformation. Saving creates a separate dataset.",
            ],
            [
              "Drafts and versions",
              "A draft is editable. Publishing creates an immutable version. Restore a version to replace the current draft.",
            ],
            [
              "Pipelines and jobs",
              "A pipeline connects processing steps. A job is one execution. Open Job runs for progress and logs.",
            ],
            [
              "Access and sharing",
              "Invite teammates from Team. Access depends on the workspace role. For external applications, issue a scoped key for a published dataset.",
            ],
          ].map(([h, t]) => (
            <details key={h}>
              <summary>{h}</summary>
              <p>{t}</p>
            </details>
          ))}
        </Panel>
      )}
      {a.feedback}
    </>
  );
}
