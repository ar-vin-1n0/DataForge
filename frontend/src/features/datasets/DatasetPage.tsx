import { useState } from "react";
import LibraryTools from "./LibraryTools";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { useStudio } from "../../app/context";
import { api } from "../../api/client";
import {
  Busy,
  ErrorText,
  Panel,
  Table,
  useData,
  useAction,
} from "../../components/ui";
import RecordGrid from "./RecordGrid";
import Quality from "../quality/Quality";
import TransformationEditor, {
  kinds,
} from "../transformations/TransformationEditor";
import Versions from "../versions/Versions";
import Publication from "../publications/Publication";
import ActionForm from "../../components/ActionForm";
export default function DatasetPage() {
  const { id } = useParams(),
    { root, ws, can, user } = useStudio();
  const path = root + "/datasets/" + id,
    [params, set] = useSearchParams(),
    requested = params.get("tab") || "Records",
    tab =
      (
        {
          Data: "Records",
          Columns: "Schema",
          History: "Versions",
          "Publish & connect": "Publishing",
        } as Record<string, string>
      )[requested] ?? requested;
  const state = useData(path + "/state"),
    reviews = useData<any[]>(path + "/reviews?limit=1"),
    latest = reviews.data?.[0];
  const ds = useData(path),
    cols = useData<any[]>(path + "/columns"),
    counts = useData(path + "/statistics");
  const a = useAction(),
    edit = can("dataset:update"),
    publish = can("dataset:publish");
  const [recordDirty, setRecordDirty] = useState(false);
  if (ds.error || cols.error)
    return <ErrorText error={ds.error || cols.error} />;
  if (!ds.data || !cols.data) return <Busy />;
  const names = cols.data.map((c) => c.name);
  return (
    <div key={id}>
      <div className="crumb">
        <Link to={"/w/" + ws.id + "/datasets"}>Datasets</Link> / Data studio
      </div>
      <h1>{ds.data.name}</h1>
      <p>
        {counts.data?.records ?? "…"} records · {counts.data?.columns ?? "…"}{" "}
        columns
      </p>
      {state.data && (
        <p>
          {state.data.latest_version
            ? "Live version " + state.data.latest_version
            : "Never published"}{" "}
          ·{" "}
          {state.data.state === "draft"
            ? "Draft changes"
            : "Draft matches live"}
          {latest && " · Review " + latest.status}
        </p>
      )}
      <ErrorText error={state.error || reviews.error} />
      {state.data &&
        reviews.data &&
        (latest?.status === "pending" && latest.requested_by === user.id ? (
          <button onClick={() => set({ tab: "Publishing", review: latest.id })}>
            Awaiting review · View submission
          </button>
        ) : latest?.status === "pending" &&
          publish &&
          latest.requested_by !== user.id ? (
          <button
            className="primary"
            onClick={() => set({ tab: "Publishing", review: latest.id })}
          >
            Review submission
          </button>
        ) : (
          state.data.state === "draft" &&
          edit && (
            <button
              className="primary"
              disabled={a.busy || recordDirty}
              title={
                recordDirty
                  ? "Save or discard your record edit first"
                  : undefined
              }
              onClick={() => {
                const direct = publish && !latest;
                if (
                  confirm(
                    direct
                      ? "Publish the current draft as a new version?"
                      : "Send this draft for approval?",
                  )
                )
                  void a.run(
                    () =>
                      api(path + (direct ? "/versions" : "/reviews"), "POST"),
                    direct ? "Published" : "Submitted for review",
                  );
              }}
            >
              {publish && !latest
                ? "Publish draft"
                : latest?.status === "pending"
                  ? "Resubmit for review"
                  : "Submit for review"}
            </button>
          )
        ))}
      <LibraryTools path={path} name={ds.data.name} />
      <div className="tabs">
        {[
          "Records",

          "Quality",
          ...(edit ? ["Transform"] : []),
          "Versions",
          "Publishing",
        ].map((t) => (
          <button
            key={t}
            aria-pressed={t === tab || (t === "Records" && tab === "Schema")}
            onClick={() => set({ tab: t })}
          >
            {(
              {
                Records: "Data",
                Versions: "History",
                Publishing: "Publish & connect",
              } as Record<string, string>
            )[t] || t}
          </button>
        ))}
      </div>
      {["Schema", "Records"].includes(tab) && (
        <div className="tabs">
          <button
            aria-pressed={tab === "Records"}
            onClick={() => set({ tab: "Records" })}
          >
            Records
          </button>
          <button
            aria-pressed={tab === "Schema"}
            onClick={() => set({ tab: "Schema" })}
          >
            Columns
          </button>
        </div>
      )}
      {tab === "Records" ? (
        <Panel title="Draft records">
          {params.has("report") && (
            <p>
              <button
                onClick={() =>
                  set({ tab: "Quality", report: params.get("report")! })
                }
              >
                Return to quality report
              </button>{" "}
              Filtered by {params.get("issue")} {params.get("issue_column")}{" "}
              <button onClick={() => set({ tab: "Records" })}>
                Clear filter
              </button>
              {edit && (
                <button
                  onClick={() =>
                    a.run(async () => {
                      const report = await api(
                        path + "/validation/reports",
                        "POST",
                      );
                      set({
                        ...Object.fromEntries(params),
                        tab: "Records",
                        report: report.id,
                        issue: params.get("issue") || "",
                      });
                    }, "Check complete")
                  }
                >
                  Run check again
                </button>
              )}
            </p>
          )}
          <RecordGrid
            onDirty={setRecordDirty}
            report={params.get("report")}
            facet={new URLSearchParams(
              [...params].filter(([k]) =>
                ["issue", "issue_column", "rule_id"].includes(k),
              ),
            ).toString()}
            key={path + (params.get("report") ?? "")}
            path={path}
            cols={cols.data}
            edit={edit}
          />
        </Panel>
      ) : tab === "Schema" ? (
        <Panel title="Dataset schema">
          <Table
            rows={cols.data}
            fields={["name", "kind"]}
            action={
              edit
                ? (c) => (
                    <div className="row">
                      <details>
                        <summary>Edit column</summary>
                        <ActionForm
                          key={c.name + "-" + c.kind}
                          label="Save column"
                          fields={[
                            {
                              key: "name",
                              label: "Column name",
                              initial: c.name,
                            },
                            {
                              key: "kind",
                              label: "Type",
                              options: kinds,
                              initial: c.kind,
                            },
                          ]}
                          submit={(v) =>
                            api(path + "/columns/" + c.id, "PUT", v)
                          }
                        />
                      </details>
                      <button
                        onClick={() => {
                          if (confirm("Remove this column and its values?"))
                            void a.run(
                              () => api(path + "/columns/" + c.id, "DELETE"),
                              "Column removed",
                            );
                        }}
                      >
                        Remove
                      </button>
                    </div>
                  )
                : undefined
            }
          />
          {edit && (
            <ActionForm
              label="Add column"
              fields={[
                { key: "name", label: "Column name" },
                { key: "kind", label: "Type", options: kinds },
              ]}
              submit={(v) => api(path + "/columns", "POST", v)}
            />
          )}
        </Panel>
      ) : tab === "Quality" ? (
        <Quality
          path={path}
          columns={names}
          edit={edit}
          filter={(report, facet) =>
            set({
              tab: "Records",
              report,
              issue: facet.code,
              ...(facet.column ? { issue_column: facet.column } : {}),
              ...(facet.rule_id ? { rule_id: facet.rule_id } : {}),
            })
          }
          clean={() => set({ tab: "Transform" })}
        />
      ) : tab === "Transform" && edit ? (
        <TransformationEditor
          key={id}
          path={path}
          columns={names}
          name={ds.data.name}
        />
      ) : tab === "Versions" ? (
        <Versions path={path} edit={edit} />
      ) : tab === "Publishing" ? (
        <Publication
          key={id}
          path={path}
          reviewId={params.get("review")}
          latestVersion={state.data?.latest_version}
        />
      ) : (
        <p>View unavailable.</p>
      )}
      {a.feedback}
    </div>
  );
}
