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
    { root, ws, can } = useStudio();
  const path = root + "/datasets/" + id,
    [params, set] = useSearchParams(),
    tab = params.get("tab") || "Records";
  const ds = useData(path),
    cols = useData<any[]>(path + "/columns"),
    counts = useData(path + "/statistics");
  const a = useAction(),
    edit = can("dataset:update"),
    publish = can("dataset:publish");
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
      <LibraryTools path={path} name={ds.data.name} />
      <div className="tabs">
        {[
          "Records",
          "Schema",
          "Quality",
          ...(edit ? ["Transform"] : []),
          "Versions",
          "Publishing",
        ].map((t) => (
          <button
            key={t}
            aria-pressed={t === tab}
            onClick={() => set({ tab: t })}
          >
            {t}
          </button>
        ))}
      </div>
      {tab === "Records" ? (
        <Panel title="Draft records">
          <RecordGrid key={path} path={path} cols={cols.data} edit={edit} />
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
        <Versions path={path} edit={edit} publish={publish} />
      ) : tab === "Publishing" ? (
        <Publication key={id} path={path} />
      ) : (
        <p>View unavailable.</p>
      )}
      {a.feedback}
    </div>
  );
}
