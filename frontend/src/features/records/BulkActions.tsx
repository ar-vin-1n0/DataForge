import { api } from "../../api/client";
import { useAction } from "../../components/ui";
import ActionForm from "../../components/ActionForm";
export default function BulkActions({
  path,
  rows,
  clear,
}: {
  path: string;
  rows: any[];
  clear: () => void;
}) {
  const a = useAction();
  if (!rows.length) return null;
  async function send(action: string, data?: unknown) {
    await api(path + "/record-batch", "POST", {
      action,
      data,
      records: rows.map((r) => ({ id: r.id, expected: r.data })),
    });
    clear();
  }
  return (
    <div className="editor">
      <h3>{rows.length} selected</h3>
      <ActionForm
        label="Update selected rows"
        confirm="Apply these values to every selected record?"
        fields={[
          {
            key: "values",
            label: "Fields to update (JSON object)",
            type: "json",
            initial: "{}",
          },
        ]}
        submit={(v) => send("edit", v.values)}
      />
      <button
        onClick={() => {
          if (confirm("Move the selected records to trash?"))
            void a.run(() => send("delete"), "Moved to trash");
        }}
      >
        Move selected to trash
      </button>
      {a.feedback}
    </div>
  );
}
