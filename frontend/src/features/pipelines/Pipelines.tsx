import { Link, useParams } from "react-router-dom";
import { useStudio } from "../../app/context";
import { api } from "../../api/client";
import {
  Busy,
  ErrorText,
  Collection,
  Panel,
  useAction,
  useData,
} from "../../components/ui";
import ActionForm from "../../components/ActionForm";
import Builder from "./PipelineBuilderPage";
const weekdays = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
];
export default function Pipelines() {
  const { root, ws, can } = useStudio(),
    { pid } = useParams(),
    base = root + "/pipelines",
    path = base + "/" + pid,
    a = useAction();
  const detail = useData(path, !!pid),
    sched = useData(path + "/schedule", !!pid);
  return (
    <>
      <div className="crumb">Workspace / Automation</div>
      <h1>Pipelines</h1>
      {pid ? (
        <>
          <Link to={"/w/" + ws.id + "/pipelines"}>← Pipeline library</Link>
          <ErrorText error={detail.error} />
          {!detail.data ? (
            <Busy />
          ) : (
            <>
              {can("pipeline:create") && (
                <details>
                  <summary>Duplicate this pipeline</summary>
                  <ActionForm
                    label="Create pipeline copy"
                    fields={[{ key: "name", label: "Copy name" }]}
                    submit={(v) =>
                      api(base, "POST", {
                        ...v,
                        max_attempts: detail.data.max_attempts,
                        steps: detail.data.steps,
                      })
                    }
                  />
                </details>
              )}
              {can("pipeline:create") ? (
                <Builder key={pid} pid={pid} initial={detail.data} />
              ) : (
                <h2>{detail.data.name}</h2>
              )}
              <Panel
                title="Execution history"
                action={
                  can("pipeline:execute") && (
                    <button
                      className="primary"
                      disabled={a.busy}
                      onClick={() =>
                        a.run(() => api(path + "/runs", "POST"), "Run queued")
                      }
                    >
                      Run pipeline
                    </button>
                  )
                }
              >
                <Collection
                  key={pid}
                  path={path + "/runs"}
                  poll
                  fields={[
                    "status",
                    "trigger",
                    "attempt",
                    "created_at",
                    "outputs",
                  ]}
                />
              </Panel>
              <Panel title="Weekly schedule">
                <p>
                  {sched.data
                    ? weekdays[sched.data.weekday] +
                      " at " +
                      String(sched.data.hour).padStart(2, "0") +
                      ":" +
                      String(sched.data.minute).padStart(2, "0") +
                      " UTC"
                    : "No schedule configured"}
                </p>
                {can("pipeline:create") && (
                  <>
                    <ActionForm
                      label="Set weekly schedule"
                      fields={[
                        { key: "day", label: "Day", options: weekdays },
                        {
                          key: "hour",
                          label: "Hour (UTC)",
                          type: "number",
                          min: 0,
                          max: 23,
                          initial: "9",
                        },
                        {
                          key: "minute",
                          label: "Minute",
                          type: "number",
                          min: 0,
                          max: 59,
                          initial: "0",
                        },
                      ]}
                      submit={({ day, ...v }) =>
                        api(path + "/schedule", "PUT", {
                          ...v,
                          weekday: weekdays.indexOf(day),
                        })
                      }
                    />
                    {sched.data && (
                      <button
                        onClick={() =>
                          a.run(
                            () => api(path + "/schedule", "DELETE"),
                            "Schedule removed",
                          )
                        }
                      >
                        Remove schedule
                      </button>
                    )}
                  </>
                )}
              </Panel>
            </>
          )}
        </>
      ) : (
        <>
          <Panel title="Pipeline library">
            <Collection
              path={base}
              fields={["name", "max_attempts"]}
              action={(r) => (
                <Link to={"/w/" + ws.id + "/pipelines/" + r.id}>
                  Open pipeline →
                </Link>
              )}
            />
          </Panel>
          {can("pipeline:create") && <Builder />}
        </>
      )}
      {a.feedback}
    </>
  );
}
