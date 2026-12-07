import { useState } from "react";
import { Link } from "react-router-dom";
import { useStudio } from "../../app/context";
import { api } from "../../api/client";
import { Field, Table, useAction } from "../../components/ui";
export default function MergeFilesWizard({
  id,
  datasets,
}: {
  id: string;
  datasets: any[];
}) {
  const { root, ws } = useStudio();
  const [other, sel] = useState(""),
    [name, n] = useState("Merged data"),
    [preview, show] = useState<any>(null),
    [out, set] = useState("");
  const a = useAction(),
    path = root + "/datasets/" + id + "/transformations",
    body = { name, steps: [{ op: "merge", other_dataset_id: other }] };
  return (
    <>
      <Field label="Append another dataset">
        <select
          value={other}
          onChange={(e) => {
            sel(e.target.value);
            show(null);
            set("");
          }}
        >
          <option value="">Choose dataset</option>
          {datasets
            .filter((d) => d.id !== id)
            .map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
        </select>
      </Field>
      <Field label="Merged dataset name">
        <input
          value={name}
          onChange={(e) => {
            n(e.target.value);
            show(null);
          }}
        />
      </Field>
      <button
        disabled={!other || !name || a.busy}
        onClick={() =>
          a.run(
            async () => show(await api(path + "/preview", "POST", body)),
            "",
          )
        }
      >
        Preview merge
      </button>
      {preview && (
        <>
          <p>{preview.total} output rows</p>
          <Table rows={preview.records} fields={Object.keys(preview.columns)} />
          <button
            className="primary"
            disabled={a.busy}
            onClick={() =>
              a.run(async () => {
                set((await api(path, "POST", body)).output_dataset_id);
                show(null);
              }, "Merged copy saved")
            }
          >
            Save merged copy
          </button>
        </>
      )}
      {out && (
        <Link to={"/w/" + ws.id + "/datasets/" + out}>Open merged dataset</Link>
      )}
      {a.feedback}
    </>
  );
}
