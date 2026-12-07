import { useState } from "react";
import { api } from "../../api/client";
import { Collection, Field, useAction } from "../../components/ui";
export type GridView = { query: string; sort: string; descending: boolean };
export default function SavedViews({
  path,
  view,
  choose,
}: {
  path: string;
  view: GridView;
  choose: (v: GridView) => void;
}) {
  const [name, n] = useState(""),
    a = useAction();
  return (
    <details>
      <summary>Saved views</summary>
      <Field label="View name">
        <input value={name} onChange={(e) => n(e.target.value)} />
      </Field>
      <button
        disabled={!name.trim() || a.busy}
        onClick={() =>
          a.run(async () => {
            await api(path + "/views", "POST", { name, ...view });
            n("");
          }, "View saved")
        }
      >
        Save current search and sort
      </button>
      <Collection
        path={path + "/views"}
        fields={["name", "query", "sort"]}
        action={(v) => (
          <div className="row">
            <button onClick={() => choose(v)}>Apply</button>
            <button
              onClick={() =>
                a.run(
                  () => api(path + "/views/" + v.id, "DELETE"),
                  "View removed",
                )
              }
            >
              Remove
            </button>
          </div>
        )}
      />
      {a.feedback}
    </details>
  );
}
