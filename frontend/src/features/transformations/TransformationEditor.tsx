import { useState } from "react";
import { Link } from "react-router-dom";
import { useStudio } from "../../app/context";
import { api } from "../../api/client";
import { Field, Panel, Table, useAction, useData } from "../../components/ui";
import ActionForm, { type Input } from "../../components/ActionForm";
export const kinds = ["text", "number", "integer", "boolean", "json"];
const operations: Record<string, string> = {
  deduplicate: "Remove duplicates",
  rename: "Rename column",
  remove: "Remove column",
  filter: "Filter rows",
  fill: "Fill missing values",
  convert: "Convert data type",
  merge: "Append dataset",
  join: "Join datasets",
  aggregate: "Group and summarize",
  calculate: "Calculate column",
};
export default function TransformationEditor({
  path,
  columns,
  name,
}: {
  path: string;
  columns: string[];
  name: string;
}) {
  const { ws, root } = useStudio(),
    ds = useData<any[]>(root + "/datasets?limit=100");
  const [op, select] = useState("deduplicate"),
    [preview, set] = useState<any>(null),
    [result, saved] = useState("");
  const a = useAction();
  const fields: Input[] = [
    { key: "name", label: "Output dataset name", initial: name + " cleaned" },
  ];
  const col = (key = "column") =>
    fields.push({ key, label: key.replace("_", " "), options: columns });
  const add = (key: string, label: string) => fields.push({ key, label });
  if (
    ["rename", "remove", "filter", "fill", "convert", "aggregate"].includes(op)
  )
    col();
  if (op === "rename") add("new_name", "New column name");
  if (op === "filter" || op === "fill")
    fields.push({
      key: op === "fill" ? "value" : "equals",
      label: "Value (JSON)",
      type: "json",
      initial: '""',
    });
  if (op === "convert")
    fields.push({ key: "kind", label: "Type", options: kinds });
  if (["merge", "join"].includes(op))
    fields.push({
      key: "other_dataset_id",
      label: "Other dataset",
      options:
        ds.data?.filter((d) => !path.endsWith(d.id)).map((d) => d.id) || [],
    });
  if (op === "join") {
    col("left_key");
    add("right_key", "Matching column in other dataset");
    fields.push({
      key: "mode",
      label: "Join type",
      options: ["inner", "left"],
    });
  }
  if (op === "aggregate") {
    col("group_by");
    fields.push({
      key: "function",
      label: "Function",
      options: ["count", "sum", "mean"],
    });
    add("output", "Result column");
  }
  if (op === "calculate") {
    col("left");
    col("right");
    fields.push({
      key: "operator",
      label: "Operation",
      options: ["add", "subtract", "multiply", "divide"],
    });
    add("output", "Result column");
  }
  return (
    <Panel title="Transform a copy">
      <Field label="Transformation">
        <select
          value={op}
          onChange={(e) => {
            select(e.target.value);
            set(null);
            saved("");
          }}
        >
          {Object.entries(operations).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
      </Field>
      <div onChange={() => set(null)}>
        <ActionForm
          key={op}
          fields={fields}
          label="Preview changes"
          submit={async ({ name, ...step }) => {
            const config = { name, steps: [{ op, ...step }] };
            set({
              config,
              before: await api(path + "/records?limit=5"),
              ...(await api(path + "/transformations/preview", "POST", config)),
            });
            saved("");
          }}
        />
      </div>
      {["merge", "join"].includes(op) &&
        ds.data?.map((d) => (
          <small key={d.id}>
            {d.name} · {d.id}
            <br />
          </small>
        ))}
      {preview && (
        <>
          <h3>Preview · {preview.total} output records</h3>
          <p>
            Destination draft: {preview.config.name} · {operations[op]}
          </p>
          <p>Operation settings: {JSON.stringify(preview.config.steps[0])}</p>
          <h4>Before · {name}</h4>
          <Table
            fields={columns}
            rows={preview.before.map((r: any) => r.data)}
          />
          <h4>After · {preview.config.name}</h4>
          <Table fields={Object.keys(preview.columns)} rows={preview.records} />
          <button
            className="primary"
            disabled={a.busy}
            onClick={() =>
              a.run(async () => {
                const r = await api(
                  path + "/transformations",
                  "POST",
                  preview.config,
                );
                saved(r.output_dataset_id);
                set(null);
              }, "Copy created")
            }
          >
            Create transformed dataset
          </button>
        </>
      )}
      {result && (
        <Link to={"/w/" + ws.id + "/datasets/" + result}>
          Open transformed dataset →
        </Link>
      )}
      {a.feedback}
    </Panel>
  );
}
