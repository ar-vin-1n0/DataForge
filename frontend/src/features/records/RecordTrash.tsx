import { api } from "../../api/client";
import { Collection, useAction } from "../../components/ui";
export default function RecordTrash({ path }: { path: string }) {
  const a = useAction();
  return (
    <details>
      <summary>Record trash</summary>
      <Collection
        path={path + "/record-trash"}
        fields={["deleted_at", "data"]}
        action={(r) => (
          <button
            onClick={() =>
              a.run(
                () => api(path + "/record-trash/" + r.id + "/restore", "POST"),
                "Record restored",
              )
            }
          >
            Restore record
          </button>
        )}
      />
      {a.feedback}
    </details>
  );
}
