import UploadPreview from "../uploads/UploadPreview";
import { useState } from "react";
import { useNavigate, useSearchParams, Link } from "react-router-dom";
import { UploadCloud, Database } from "lucide-react";
import { useStudio } from "../../app/context";
import { api, download } from "../../api/client";
import { Collection, Panel, Field, useAction } from "../../components/ui";
import ActionForm from "../../components/ActionForm";
export default function DatasetList() {
  const { ws, root, can } = useStudio(),
    nav = useNavigate();
  const [params] = useSearchParams();
  const [panel, set] = useState(
      params.has("import")
        ? "Import"
        : params.has("history")
          ? "Upload history"
          : "Library",
    ),
    [file, pick] = useState<File | null>(null),
    [name, n] = useState(""),
    [background, bg] = useState(false),
    [ready, setReady] = useState(false),
    [identifier, setIdentifier] = useState(""),
    [sheet, setSheet] = useState("");
  const a = useAction(),
    base = "/w/" + ws.id;
  return (
    <>
      <div className="heading">
        <div>
          <div className="crumb">Workspace / Data studio</div>
          <h1>Datasets</h1>
        </div>
        {can("dataset:create") && (
          <button className="primary" onClick={() => set("Import")}>
            <UploadCloud size={17} />
            Import data
          </button>
        )}
      </div>
      <div className="tabs">
        {[
          "Library",
          "Favorites",
          "Recently opened",
          "Upload history",
          ...(can("dataset:create") ? ["Import", "Create dataset"] : []),
        ].map((p) => (
          <button key={p} aria-pressed={p === panel} onClick={() => set(p)}>
            {p}
          </button>
        ))}
      </div>
      <Panel title={panel === "Library" ? "Dataset library" : panel}>
        {["Library", "Favorites", "Recently opened"].includes(panel) ? (
          <Collection
            key={panel}
            path={
              root +
              (panel === "Library"
                ? "/datasets?order=recent"
                : "/library/" +
                  (panel === "Favorites" ? "favorites" : "recent"))
            }
            fields={["name", "created_at"]}
            action={(r) => (
              <div className="row">
                <Link to={base + "/datasets/" + r.id}>Open dataset →</Link>
                {panel === "Favorites" && (
                  <button
                    onClick={() =>
                      a.run(
                        () =>
                          api(
                            root + "/datasets/" + r.id + "/favorite",
                            "DELETE",
                          ),
                        "Removed from favorites",
                      )
                    }
                  >
                    Remove favorite
                  </button>
                )}
              </div>
            )}
          />
        ) : panel === "Upload history" ? (
          <Collection
            path={root + "/datasets/uploads"}
            fields={["source", "filename", "row_count", "created_at"]}
            action={(r) => (
              <div className="row">
                <Link to={base + "/datasets/" + r.dataset_id}>
                  Open dataset
                </Link>
                <button
                  onClick={() =>
                    a.run(
                      () =>
                        download(
                          root + "/datasets/uploads/" + r.id + "/file",
                          r.filename,
                        ),
                      "Downloaded",
                    )
                  }
                >
                  Download
                </button>
              </div>
            )}
          />
        ) : !can("dataset:create") ? null : panel === "Create dataset" ? (
          <>
            <Link to={base + "/templates"}>Templates</Link>
            <ActionForm
              label="Create dataset"
              fields={[{ key: "name", label: "Dataset name" }]}
              submit={async (v) =>
                nav(
                  base +
                    "/datasets/" +
                    (await api(root + "/datasets", "POST", v)).id,
                )
              }
            />
          </>
        ) : (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void a.run(async () => {
                if (!file) throw Error("Choose a file");
                const f = new FormData();
                f.set("name", name);
                f.set("file", file);
                if (identifier) f.set("identifier", identifier);
                if (sheet) f.set("sheet", sheet);
                const res = await api(
                  root + (background ? "/jobs/imports" : "/datasets/uploads"),
                  "POST",
                  f,
                );
                nav(
                  base +
                    (background
                      ? "/jobs?job=" + res.id
                      : "/datasets/" + res.dataset_id),
                );
              }, "");
            }}
          >
            <label className="drop">
              <UploadCloud size={32} />
              <b>Choose a data file</b>
              <span>CSV, Excel (.xlsx), or JSON</span>
              <input
                aria-label="Data file"
                type="file"
                required
                accept=".csv,.json,.xlsx"
                onChange={(e) => {
                  const f = e.target.files?.[0] || null;
                  setReady(false);
                  setIdentifier("");
                  pick(f);
                  setSheet("");
                  n(f?.name.replace(/\.[^.]+$/, "") || "");
                }}
              />
            </label>
            {file && (
              <UploadPreview
                file={file}
                path={root}
                sheet={sheet}
                ready={setReady}
                identifier={identifier}
                setIdentifier={(v) => {
                  setReady(false);
                  setIdentifier(v);
                }}
                setSheet={(v) => {
                  setReady(false);
                  setIdentifier("");
                  setSheet(v);
                }}
              />
            )}
            <Field label="Dataset name">
              <input
                required
                value={name}
                onChange={(e) => n(e.target.value)}
              />
            </Field>
            <label>
              <input
                type="checkbox"
                checked={background}
                onChange={(e) => bg(e.target.checked)}
              />{" "}
              Run as a background job
            </label>
            <button disabled={a.busy || !ready} className="primary">
              <Database size={16} />
              Import dataset
            </button>
          </form>
        )}
        {a.feedback}
      </Panel>
    </>
  );
}
