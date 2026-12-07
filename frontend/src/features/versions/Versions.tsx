import { useState } from "react";
import { api, download } from "../../api/client";
import {
  Panel,
  Collection,
  Table,
  useAction,
  useData,
  ErrorText,
} from "../../components/ui";
import ActionForm from "../../components/ActionForm";
export default function Versions({
  path,
  edit,
  publish,
}: {
  path: string;
  edit: boolean;
  publish: boolean;
}) {
  const lineage = useData<any[]>(path + "/lineage");
  const a = useAction(),
    [diff, set] = useState<any>(null);
  return (
    <>
      <Panel title="Published versions">
        {publish && (
          <ActionForm
            label="Publish draft"
            confirm="Publish the current draft as a new version?"
            submit={() => api(path + "/versions", "POST")}
          />
        )}
        <Collection
          path={path + "/versions"}
          fields={["version", "created_at"]}
          action={(v) => (
            <div className="row">
              {["csv", "json", "xlsx"].map((f) => (
                <button
                  key={f}
                  onClick={() =>
                    a.run(
                      () =>
                        download(
                          path +
                            "/versions/" +
                            v.version +
                            "/export?format=" +
                            f,
                          "version-" + v.version + "." + f,
                        ),
                      "Downloaded",
                    )
                  }
                >
                  {f.toUpperCase()}
                </button>
              ))}
              {edit && (
                <button
                  onClick={() => {
                    if (confirm("Replace the draft with this version?"))
                      void a.run(
                        () =>
                          api(
                            path + "/versions/" + v.version + "/restore",
                            "POST",
                          ),
                        "Draft restored",
                      );
                  }}
                >
                  Restore
                </button>
              )}
            </div>
          )}
        />
        {a.feedback}
      </Panel>
      <Panel title="Compare two versions">
        <ActionForm
          fields={[
            { key: "before", label: "Earlier version", type: "number", min: 1 },
            { key: "after", label: "Later version", type: "number", min: 1 },
          ]}
          label="Compare versions"
          submit={async (v) =>
            set(
              await api(
                path +
                  "/versions/compare?before=" +
                  v.before +
                  "&after=" +
                  v.after,
              ),
            )
          }
        />
        {diff && (
          <Table
            rows={[diff]}
            fields={["added", "modified", "removed", "columns"]}
          />
        )}
      </Panel>
      <Panel title="Dataset lineage">
        <ErrorText error={lineage.error} />
        <Table
          rows={lineage.data || []}
          fields={["operation", "source_id", "dataset_id"]}
        />
      </Panel>
      <Panel title="Change history">
        <Collection
          path={path + "/changes"}
          fields={["action", "created_at"]}
        />
      </Panel>
    </>
  );
}
