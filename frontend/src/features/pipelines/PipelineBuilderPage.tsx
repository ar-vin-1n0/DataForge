import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { GitBranch, ArrowDown } from "lucide-react";
import { useStudio } from "../../app/context";
import { api } from "../../api/client";
import { Field, Panel, useData, useAction } from "../../components/ui";
import PipelineCanvas from "./PipelineCanvas";
import { simpleSteps } from "./pipelineSerializer";
import type { Node } from "./pipelines.types";
export default function Builder({
  initial,
  pid,
}: {
  initial?: any;
  pid?: string;
}) {
  const { ws, root, prefs } = useStudio(),
    nav = useNavigate(),
    ds = useData<any[]>(root + "/datasets?limit=100"),
    cs = useData<any[]>(root + "/connectors?limit=100");
  const [advanced, adv] = useState(!!pid || prefs.interface === "advanced"),
    [name, n] = useState(initial?.name || ""),
    [attempts, max] = useState(initial?.max_attempts ?? 3),
    [input, inp] = useState(""),
    [template, t] = useState("clean-review"),
    [steps, set] = useState<Node[]>(initial?.steps || []),
    [kind, k] = useState("dataset"),
    [source, src] = useState(""),
    [dep, req] = useState<string[]>([]),
    [key, ident] = useState(""),
    [json, config] = useState(
      '{"name":"Cleaned","steps":[{"op":"deduplicate"}]}',
    );
  const [inspection, inspect] = useState("");
  const a = useAction();
  const graph = advanced ? steps : simpleSteps(input, template);
  function add() {
    if (
      !/^[A-Za-z][A-Za-z0-9_-]{0,47}$/.test(key) ||
      steps.some((s) => s.key === key)
    )
      throw Error("Choose a unique step identifier beginning with a letter");
    let operation: Record<string, any> = { kind };
    if (kind === "dataset" || kind === "connector") {
      if (!input) throw Error("Select an input");
      operation[kind + "_id"] = input;
    } else {
      if (!source) throw Error("Choose an upstream step");
      operation.source = source;
      if (kind === "transform") operation.pipeline = JSON.parse(json);
    }
    set([...steps, { key, requires: dep, operation }]);
    ident("");
    req([]);
  }
  return (
    <Panel title={pid ? "Edit workflow" : "Build a pipeline"}>
      <Field label="Pipeline name">
        <input value={name} onChange={(e) => n(e.target.value)} required />
      </Field>
      {!pid && (
        <div className="tabs">
          <button aria-pressed={!advanced} onClick={() => adv(false)}>
            Guided
          </button>
          <button
            aria-pressed={advanced}
            onClick={() => {
              if (!advanced && input && !steps.length)
                set(simpleSteps(input, template));
              adv(true);
            }}
          >
            Advanced
          </button>
        </div>
      )}
      {advanced && (
        <>
          <Field label="Step identifier">
            <input
              value={key}
              onChange={(e) => ident(e.target.value)}
              placeholder="supplier_input"
            />
          </Field>
          <Field label="Step type">
            <select
              value={kind}
              onChange={(e) => {
                k(e.target.value);
                inp("");
              }}
            >
              {["dataset", "connector", "validate", "transform", "review"].map(
                (v) => (
                  <option key={v}>{v}</option>
                ),
              )}
            </select>
          </Field>
        </>
      )}
      {!advanced || ["dataset", "connector"].includes(kind) ? (
        <Field
          label={
            advanced && kind === "connector"
              ? "Source connector"
              : "Source dataset"
          }
        >
          <select value={input} onChange={(e) => inp(e.target.value)}>
            <option value="">Choose a source</option>
            {(advanced && kind === "connector" ? cs : ds).data?.map((r) => (
              <option key={r.id} value={r.id}>
                {r.name}
              </option>
            ))}
          </select>
        </Field>
      ) : (
        <Field label="Source step">
          <select value={source} onChange={(e) => src(e.target.value)}>
            <option value="">Choose a step</option>
            {steps.map((s) => (
              <option key={s.key}>{s.key}</option>
            ))}
          </select>
        </Field>
      )}
      {advanced ? (
        <>
          {kind === "transform" && (
            <Field label="Transformation configuration">
              <textarea
                rows={4}
                value={json}
                onChange={(e) => config(e.target.value)}
              />
            </Field>
          )}
          <details>
            <summary>Additional prerequisites</summary>
            {steps.map((s) => (
              <label key={s.key}>
                <input
                  type="checkbox"
                  checked={dep.includes(s.key)}
                  onChange={(e) =>
                    req(
                      e.target.checked
                        ? [...dep, s.key]
                        : dep.filter((v) => v !== s.key),
                    )
                  }
                />
                {s.key}
              </label>
            ))}
          </details>
          <button onClick={() => a.run(async () => add(), "")}>Add step</button>
        </>
      ) : (
        <Field label="Workflow">
          <select value={template} onChange={(e) => t(e.target.value)}>
            <option value="clean-review">
              Remove duplicates, validate, and request review
            </option>
            <option value="validate">Validate records</option>
            <option value="review">Validate and request review</option>
          </select>
        </Field>
      )}
      {advanced && <PipelineCanvas steps={steps} change={set} />}
      {graph.length > 0 && (
        <div className="step-inspector">
          <Field label="Inspect step">
            <select
              value={inspection}
              onChange={(e) => inspect(e.target.value)}
            >
              <option value="">Choose a step</option>
              {graph.map((node) => (
                <option key={node.key}>{node.key}</option>
              ))}
            </select>
          </Field>
          {graph.some((node) => node.key === inspection) && (
            <pre>
              {JSON.stringify(
                graph.find((node) => node.key === inspection),
                null,
                2,
              )}
            </pre>
          )}
        </div>
      )}
      <div className="graph">
        {graph.map((s, i) => (
          <div key={s.key}>
            <div className="node">
              <GitBranch size={18} />
              <b>{s.key}</b>
              <small>{s.operation.kind}</small>
              <span>
                {[s.operation.source, ...(s.requires || [])]
                  .filter(Boolean)
                  .join(", ")}
              </span>
              {advanced && (
                <button
                  onClick={() => {
                    if (
                      steps.some(
                        (v) =>
                          v.operation.source === s.key ||
                          v.requires?.includes(s.key),
                      )
                    )
                      return void a.run(async () => {
                        throw Error("Remove dependent steps first");
                      });
                    set(steps.filter((v) => v.key !== s.key));
                    src("");
                    req([]);
                  }}
                >
                  Remove
                </button>
              )}
            </div>
            {i < graph.length - 1 && <ArrowDown size={15} />}
          </div>
        ))}
      </div>
      <Field label="Maximum attempts">
        <input
          type="number"
          min={1}
          max={5}
          value={attempts}
          onChange={(e) => max(Number(e.target.value))}
        />
      </Field>
      <button
        className="primary"
        disabled={
          a.busy || !name.trim() || (!advanced && !input) || !graph.length
        }
        onClick={() =>
          a.run(async () => {
            if (pid && !confirm("Save changes and clear the current schedule?"))
              return;
            const r = await api(
              root + "/pipelines" + (pid ? "/" + pid : ""),
              pid ? "PUT" : "POST",
              { name, steps: graph, max_attempts: attempts },
            );
            nav("/w/" + ws.id + "/pipelines/" + r.id);
          }, "Pipeline saved")
        }
      >
        Save pipeline
      </button>
      {a.feedback}
    </Panel>
  );
}
