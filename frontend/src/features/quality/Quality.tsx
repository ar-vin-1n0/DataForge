import { useSearchParams } from "react-router-dom";
import { useState } from "react";
import { api } from "../../api/client";
import {
  Field,
  Panel,
  Collection,
  useAction,
  useData,
  ErrorText,
} from "../../components/ui";
import ActionForm, { type Input } from "../../components/ActionForm";
export default function Quality({
  path,
  columns,
  edit,
  clean,
  filter,
}: {
  path: string;
  columns: string[];
  edit: boolean;
  clean: () => void;
  filter: (
    id: string,
    facet: { code: string; column?: string; rule_id?: string },
  ) => void;
}) {
  const [kind, k] = useState("required"),
    [report, set] = useState<any>();
  const a = useAction(),
    base = path + "/validation";
  const [params] = useSearchParams();
  const linked = useData(
    base + "/reports/" + params.get("report"),
    !!params.get("report"),
  );
  const active = report ?? linked.data;
  const facets = useData<any[]>(
    base + "/reports/" + active?.id + "/facets",
    !!active,
  );
  const fields: Input[] = [
    { key: "column", label: "Column", options: columns },
  ];
  if (["min", "max"].includes(kind))
    fields.push({ key: "value", label: "Limit", type: "number" });
  if (kind === "one_of")
    fields.push({
      key: "values",
      label: "Allowed values (JSON array)",
      type: "json",
    });
  return (
    <>
      <Panel title="Quality checks">
        {edit && (
          <button
            className="primary"
            disabled={a.busy}
            onClick={() =>
              a.run(
                async () => set(await api(base + "/reports", "POST")),
                "Validation complete",
              )
            }
          >
            Run validation
          </button>
        )}
        <Collection
          path={base + "/reports"}
          fields={["created_at", "total", "invalid"]}
          action={(r) => <button onClick={() => set(r)}>Inspect report</button>}
        />
        {active && (
          <>
            <h3>
              {active.invalid} invalid of {active.total} records
            </h3>
            <ErrorText error={facets.error} />
            {facets.data?.map((facet) => (
              <button
                key={JSON.stringify(facet)}
                onClick={() => filter(active.id, facet)}
              >
                {facet.code} {facet.column} · {facet.rows}{" "}
                {facet.rows === 1 ? "row" : "rows"}
              </button>
            ))}
            {active.counts?.duplicate && edit ? (
              <button onClick={clean}>Preview duplicate removal →</button>
            ) : null}
            <Collection
              key={active.id}
              path={base + "/reports/" + active.id + "/invalid-records"}
              fields={["data", "issues"]}
            />
          </>
        )}
      </Panel>
      <Panel title="Validation rules">
        <Collection
          path={base + "/rules"}
          fields={["definition"]}
          action={
            edit
              ? (r) => (
                  <button
                    onClick={() =>
                      a.run(
                        () => api(base + "/rules/" + r.id, "DELETE"),
                        "Rule removed",
                      )
                    }
                  >
                    Remove
                  </button>
                )
              : undefined
          }
        />
        {edit && (
          <details>
            <summary>Add rule</summary>
            <Field label="Rule">
              <select value={kind} onChange={(e) => k(e.target.value)}>
                {["required", "unique", "min", "max", "one_of"].map((x) => (
                  <option key={x}>{x}</option>
                ))}
              </select>
            </Field>
            <ActionForm
              key={kind}
              fields={fields}
              label="Save rule"
              submit={(v) => api(base + "/rules", "POST", { kind, ...v })}
            />
          </details>
        )}
      </Panel>
      {a.feedback}
    </>
  );
}
