import BulkActions from "../records/BulkActions";
import RecordTrash from "../records/RecordTrash";
import { useUnsavedChanges } from "../../hooks/useUnsavedChanges";
import { useDebounce } from "../../hooks/useDebounce";
import SavedViews from "../records/SavedViews";
import { useState } from "react";
import {
  Field,
  Pager,
  useData,
  ErrorText,
  Empty,
  useAction,
  display,
} from "../../components/ui";
import { api } from "../../api/client";
import ActionForm from "../../components/ActionForm";
function inputValue(value: unknown, kind: string) {
  if (value == null) return "";
  return kind === "text" ? String(value) : JSON.stringify(value);
}
export default function RecordGrid({
  path,
  cols,
  edit,
}: {
  path: string;
  cols: any[];
  edit: boolean;
}) {
  const [search, set] = useState(""),
    [page, pg] = useState(0),
    [sort, sortBy] = useState(""),
    [desc, reverse] = useState(false),
    [row, choose] = useState<any>(null),
    [selected, select] = useState<any[]>([]);
  useUnsavedChanges(!!row);
  const query = useDebounce(search);
  const data = useData<any[]>(
    path +
      "/records?limit=25&offset=" +
      25 * page +
      "&q=" +
      encodeURIComponent(query) +
      (sort ? "&sort=" + encodeURIComponent(sort) + "&descending=" + desc : ""),
  );
  const a = useAction();
  return (
    <>
      <SavedViews
        path={path}
        view={{ query: search, sort, descending: desc }}
        choose={(v) => {
          set(v.query);
          sortBy(v.sort);
          reverse(v.descending);
          pg(0);
        }}
      />
      <div className="toolbar">
        <input
          aria-label="Search records"
          placeholder="Search records…"
          value={search}
          onChange={(e) => {
            set(e.target.value);
            pg(0);
          }}
        />
        {edit && (
          <button onClick={() => choose({ data: {} })}>Add record</button>
        )}
      </div>
      <ErrorText error={data.error} />
      <div className="scroll">
        <table>
          <thead>
            <tr>
              {edit && <th>Select</th>}
              {cols.map((c) => (
                <th key={c.id}>
                  <button
                    onClick={() => {
                      sortBy(c.name);
                      reverse(sort === c.name && !desc);
                      pg(0);
                    }}
                  >
                    {c.name}
                    {sort === c.name ? (desc ? " ↓" : " ↑") : ""}
                  </button>
                  <small>{c.kind}</small>
                </th>
              ))}
              {edit && <th>Actions</th>}
            </tr>
          </thead>
          <tbody>
            {data.data?.map((r) => (
              <tr key={r.id}>
                {edit && (
                  <td>
                    <input
                      type="checkbox"
                      disabled={
                        selected.length >= 100 &&
                        !selected.some((s) => s.id === r.id)
                      }
                      aria-label={"Select record " + r.id}
                      checked={selected.some((s) => s.id === r.id)}
                      onChange={(e) =>
                        select(
                          e.target.checked
                            ? [...selected, r]
                            : selected.filter((s) => s.id !== r.id),
                        )
                      }
                    />
                  </td>
                )}
                {cols.map((c) => (
                  <td key={c.id}>
                    {display(
                      Object.hasOwn(r.data, c.name) ? r.data[c.name] : null,
                    )}
                  </td>
                ))}
                {edit && (
                  <td>
                    <button onClick={() => choose(r)}>Edit</button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {data.data?.length === 0 && <Empty>No matching records</Empty>}
      <Pager page={page} set={pg} more={data.data?.length === 25} />
      {edit && (
        <>
          <BulkActions path={path} rows={selected} clear={() => select([])} />
          <RecordTrash path={path} />
        </>
      )}
      {row && (
        <section className="editor">
          <h3>{row.id ? "Edit record" : "Add record"}</h3>
          <form
            key={row.id || "new"}
            onSubmit={(e) => {
              e.preventDefault();
              const f = new FormData(e.currentTarget);
              void a.run(async () => {
                const values = Object.fromEntries(
                  cols
                    .filter(
                      (c) =>
                        !row.id ||
                        f.get(c.name) !== inputValue(row.data[c.name], c.kind),
                    )
                    .map((c) => {
                      const v = String(f.get(c.name) ?? "");
                      return [
                        c.name,
                        v === "" ? null : c.kind === "text" ? v : JSON.parse(v),
                      ];
                    }),
                );
                await api(
                  path + "/records" + (row.id ? "/" + row.id : ""),
                  row.id ? "PATCH" : "POST",
                  row.id
                    ? { data: values, expected: row.data }
                    : { data: values },
                );
                choose(null);
              }, "Record saved");
            }}
          >
            {cols.map((c) => (
              <Field key={c.id} label={c.name}>
                <input
                  name={c.name}
                  defaultValue={inputValue(row.data[c.name], c.kind)}
                />
              </Field>
            ))}
            <button className="primary" disabled={a.busy}>
              Save record
            </button>
            <button type="button" onClick={() => choose(null)}>
              Cancel
            </button>
          </form>
          {row.id && (
            <ActionForm
              label="Delete record"
              confirm="Delete this record?"
              submit={async () => {
                await api(path + "/record-batch", "POST", {
                  action: "delete",
                  records: [{ id: row.id, expected: row.data }],
                });
                choose(null);
              }}
            />
          )}
        </section>
      )}
      {a.feedback}
    </>
  );
}
