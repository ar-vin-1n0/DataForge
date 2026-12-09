import { ChangeList } from "../publications/Publication";
import { useState } from "react";
import { api } from "../../api/client";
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
}: {
  path: string;
  edit: boolean;
}) {
  const state = useData(path + "/state"),
    versions = useData<any[]>(path + "/versions?limit=100");
  const options = (versions.data ?? []).map((v) => String(v.version));
  const lineage = useData<any[]>(path + "/lineage");
  const a = useAction(),
    [diff, set] = useState<any>(null);
  return (
    <>
      <Panel title="Published versions">
        <Collection
          path={path + "/versions"}
          fields={["version", "created_at"]}
          action={(v) => (
            <div className="row">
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
                        "Draft restored. Live version " +
                          state.data?.latest_version +
                          " remains published.",
                      );
                  }}
                >
                  Restore to draft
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
            { key: "before", label: "Earlier version", options },
            { key: "after", label: "Later version", options },
          ]}
          label="Compare versions"
          submit={async (v) => {
            const [before, after] = await Promise.all([
              api(path + "/versions/" + v.before),
              api(path + "/versions/" + v.after),
            ]);
            set({
              before,
              after,
              summary: await api(
                path +
                  "/versions/compare?before=" +
                  v.before +
                  "&after=" +
                  v.after,
              ),
            });
          }}
        />
        {diff && (
          <>
            <p>
              {diff.summary.added.length} added · {diff.summary.modified.length}{" "}
              modified · {diff.summary.removed.length} removed
            </p>
            <ChangeList
              before={diff.before.records}
              after={diff.after.records}
            />
          </>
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
