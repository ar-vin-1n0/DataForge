import { useState } from "react";
import { Link } from "react-router-dom";
import { useStudio } from "../../app/context";
import { useData, Field, Panel, ErrorText } from "../../components/ui";
import Clean from "./CleanDataWizard";
import Merge from "./MergeFilesWizard";
import Convert from "./ConvertFileWizard";
export default function QuickActionsPanel() {
  const { root, ws, can } = useStudio(),
    ds = useData<any[]>(root + "/datasets?limit=100&order=recent"),
    [id, pick] = useState(""),
    [task, choose] = useState("");
  return (
    <Panel title="Work with a file">
      <div className="choices">
        {(can("dataset:update")
          ? ["Clean data", "Merge files", "Convert file"]
          : ["Convert file"]
        ).map((t) => (
          <button key={t} aria-pressed={t === task} onClick={() => choose(t)}>
            {t}
          </button>
        ))}
      </div>
      {task && (
        <>
          <Field label="Select a dataset">
            <select value={id} onChange={(e) => pick(e.target.value)}>
              <option value="">Choose dataset</option>
              {ds.data?.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.name}
                </option>
              ))}
            </select>
          </Field>
          <ErrorText error={ds.error} />
          {can("dataset:create") && (
            <Link to={"/w/" + ws.id + "/datasets?import=1"}>
              Import another file
            </Link>
          )}
          {id &&
            (task === "Clean data" ? (
              <Clean id={id} />
            ) : task === "Merge files" ? (
              <Merge key={id} id={id} datasets={ds.data || []} />
            ) : (
              <Convert
                id={id}
                name={ds.data?.find((d) => d.id === id)?.name || "dataset"}
              />
            ))}
        </>
      )}
    </Panel>
  );
}
