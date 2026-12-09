import BulkActions from "../records/BulkActions";
import RecordTrash from "../records/RecordTrash";
import { useUnsavedChanges } from "../../hooks/useUnsavedChanges";
import { useDebounce } from "../../hooks/useDebounce";
import SavedViews from "../records/SavedViews";
import { useEffect, useRef, useState } from "react";
import {
  Field,
  Pager,
  useData,
  ErrorText,
  Empty,
  useAction,
  display,
} from "../../components/ui";
import { api, ApiError } from "../../api/client";
import ActionForm from "../../components/ActionForm";
function inputValue(value: unknown, kind: string) {
  if (value == null) return "";
  return kind === "text" ? String(value) : JSON.stringify(value);
}
export default function RecordGrid({
  path,
  cols,
  edit,
  report,
  facet,
  onDirty,
}: {
  path: string;
  cols: any[];
  edit: boolean;
  report: string | null;
  facet: string;
  onDirty: (dirty: boolean) => void;
}) {
  const [search, set] = useState(""),
    [page, pg] = useState(0),
    [sort, sortBy] = useState(""),
    [desc, reverse] = useState(false),
    [row, choose] = useState<any>(null),
    [selected, select] = useState<any[]>([]);
  const [field, setField] = useState(""),
    [equals, setEquals] = useState("");
  const match = useDebounce(equals);
  const [latest, setLatest] = useState<any>(null);
  const saving = useRef(false);
  const [dirty, setDirty] = useState(false);
  useEffect(() => {
    onDirty(dirty);
    return () => onDirty(false);
  }, [dirty, onDirty]);
  const [pending, setPending] = useState<(() => void) | null>(null);
  const [hidden, setHidden] = useState<string[]>([]);
  const identifier =
    cols.find((c) => c.is_identifier) ??
    cols.find((c) =>
      ["product_id", "sku", "id"].includes(c.name.toLowerCase()),
    ) ??
    cols[0];
  const visible = [identifier, ...cols.filter((c) => c !== identifier)].filter(
    (c) => c && !hidden.includes(c.name),
  );
  const blocker = useUnsavedChanges(dirty);
  const dialog = useRef<HTMLDialogElement>(null);
  const grid = useRef<HTMLDivElement>(null);
  const opener = useRef<HTMLElement | null>(null);
  const warning = blocker.state === "blocked" || !!pending;
  useEffect(() => {
    if (warning) dialog.current?.showModal();
    else dialog.current?.close();
  }, [warning]);
  function guard(action: () => void) {
    if (dirty) setPending(() => action);
    else action();
  }
  function open(record: any, button: HTMLElement) {
    if (row && row.id === record.id) return;
    guard(() => {
      opener.current = button;
      setDirty(false);
      setLatest(null);
      choose(record);
    });
  }
  function close() {
    setDirty(false);
    choose(null);
    requestAnimationFrame(() =>
      (opener.current?.isConnected ? opener.current : grid.current)?.focus(),
    );
  }
  function keep() {
    setPending(null);
    if (blocker.state === "blocked") blocker.reset();
  }
  function discard() {
    setDirty(false);
    setPending(null);
    if (blocker.state === "blocked") blocker.proceed();
    else pending?.();
  }
  const query = useDebounce(search);
  const data = useData<any[]>(
    path +
      "/records?limit=26&offset=" +
      25 * page +
      "&q=" +
      encodeURIComponent(query) +
      (field ? "&" + new URLSearchParams({ field, equals: match }) : "") +
      (report
        ? "&" + new URLSearchParams({ report_id: report }) + "&" + facet
        : "") +
      (sort ? "&sort=" + encodeURIComponent(sort) + "&descending=" + desc : ""),
  );
  useEffect(() => {
    if (page > 0 && data.data?.length === 0) pg(page - 1);
  }, [data.data, page]);
  const a = useAction();
  return (
    <>
      <div className="grid-controls">
        <SavedViews
          path={path}
          view={{ query: search, sort, descending: desc }}
          choose={(v) => {
            set(v.query);
            setField("");
            setEquals("");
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
            <button onClick={(e) => open({ data: {} }, e.currentTarget)}>
              Add record
            </button>
          )}
        </div>
        <details>
          <summary>Filter records</summary>
          <label>
            Column{" "}
            <select
              value={field}
              onChange={(e) => {
                setField(e.target.value);
                pg(0);
              }}
            >
              <option value="">All columns</option>
              {cols.map((c) => (
                <option key={c.id}>{c.name}</option>
              ))}
            </select>
          </label>
          {field && (
            <label>
              Equals{" "}
              <input
                value={equals}
                onChange={(e) => {
                  setEquals(e.target.value);
                  pg(0);
                }}
              />
            </label>
          )}
        </details>
        <label>
          Sort{" "}
          <select
            value={sort}
            onChange={(e) => {
              sortBy(e.target.value);
              pg(0);
            }}
          >
            <option value="">Creation order</option>
            {cols.map((c) => (
              <option key={c.id}>{c.name}</option>
            ))}
          </select>
        </label>
        {sort && (
          <button
            onClick={() => {
              reverse(!desc);
              pg(0);
            }}
          >
            {desc ? "Descending" : "Ascending"}
          </button>
        )}
        <details>
          <summary>Column visibility</summary>
          {cols.map((c) => (
            <label key={c.id}>
              <input
                aria-label={"Show column " + c.name}
                type="checkbox"
                checked={!hidden.includes(c.name)}
                onChange={() =>
                  setHidden(
                    hidden.includes(c.name)
                      ? hidden.filter((x) => x !== c.name)
                      : [...hidden, c.name],
                  )
                }
              />
              {c.name}
            </label>
          ))}
        </details>
      </div>
      <ErrorText error={data.error} />
      <div
        className={"scroll record-grid" + (edit ? " selectable" : "")}
        aria-label="Records"
        tabIndex={-1}
        ref={grid}
      >
        <table>
          <thead>
            <tr>
              {edit && <th>Select</th>}
              {visible.map((c) => (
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
            {data.data?.slice(0, 25).map((r) => (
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
                {visible.map((c) => (
                  <td key={c.id}>
                    {display(
                      Object.hasOwn(r.data, c.name) ? r.data[c.name] : null,
                    )}
                  </td>
                ))}
                {edit && (
                  <td>
                    <button onClick={(e) => open(r, e.currentTarget)}>
                      Edit
                    </button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {data.data?.length === 0 && (
        <Empty>
          {query ? (
            <>
              No matching records{" "}
              <button
                onClick={() => {
                  set("");
                  pg(0);
                }}
              >
                Clear search
              </button>
            </>
          ) : field ? (
            <button
              onClick={() => {
                setField("");
                pg(0);
              }}
            >
              No matching records · Clear filter
            </button>
          ) : report ? (
            "No records match this issue"
          ) : (
            "No records yet"
          )}
        </Empty>
      )}
      <Pager page={page} set={pg} more={(data.data?.length ?? 0) > 25} />
      {edit && (
        <>
          <BulkActions path={path} rows={selected} clear={() => select([])} />
          <RecordTrash path={path} />
        </>
      )}
      {row && (
        <section
          key={row.id ?? "new"}
          aria-label="Record editor"
          role="region"
          className="editor record-sheet"
        >
          <h3>
            {row.id
              ? "Edit record · " +
                String(
                  row.data[identifier?.name] ??
                    row.data.product_id ??
                    row.data.sku ??
                    row.id,
                )
              : "Add record"}
          </h3>
          <form
            key={row.id || "new"}
            onChange={(e) => {
              const values = new FormData(e.currentTarget);
              setDirty(
                cols.some(
                  (c) =>
                    values.get(c.name) !== inputValue(row.data[c.name], c.kind),
                ),
              );
            }}
            onSubmit={(e) => {
              e.preventDefault();
              if (saving.current) return;
              saving.current = true;
              const f = new FormData(e.currentTarget);
              void a
                .run(async () => {
                  const values = Object.fromEntries(
                    cols
                      .filter(
                        (c) =>
                          !row.id ||
                          f.get(c.name) !==
                            inputValue(row.data[c.name], c.kind),
                      )
                      .map((c) => {
                        const v = String(f.get(c.name) ?? "");
                        return [
                          c.name,
                          v === ""
                            ? null
                            : c.kind === "text"
                              ? v
                              : JSON.parse(v),
                        ];
                      }),
                  );
                  try {
                    await api(
                      path + "/records" + (row.id ? "/" + row.id : ""),
                      row.id ? "PATCH" : "POST",
                      row.id
                        ? { data: values, expected: latest?.data ?? row.data }
                        : { data: values },
                    );
                  } catch (error) {
                    if (error instanceof ApiError && error.status === 409)
                      setLatest(await api(path + "/records/" + row.id));
                    throw error;
                  }
                  close();
                }, "Record saved")
                .finally(() => {
                  saving.current = false;
                });
            }}
          >
            {cols.map((c) => (
              <Field key={c.id} label={c.name}>
                <input
                  type={
                    ["integer", "number"].includes(c.kind) ? "number" : "text"
                  }
                  step={c.kind === "integer" ? 1 : "any"}
                  autoFocus={c === cols[0]}
                  name={c.name}
                  defaultValue={inputValue(row.data[c.name], c.kind)}
                />
              </Field>
            ))}
            <button className="primary" disabled={a.busy}>
              Save record
            </button>
            <button type="button" onClick={() => guard(close)}>
              Cancel
            </button>
          </form>
          {latest && (
            <section>
              <h3>Latest saved values</h3>
              <pre>{JSON.stringify(latest.data, null, 2)}</pre>
              <p>Saving again applies your changed fields to these values.</p>
            </section>
          )}
          {a.feedback}
          {row.id && (
            <ActionForm
              label="Delete record"
              confirm="Delete this record?"
              submit={async () => {
                await api(path + "/record-batch", "POST", {
                  action: "delete",
                  records: [{ id: row.id, expected: row.data }],
                });
                opener.current = null;
                close();
              }}
            />
          )}
        </section>
      )}
      <dialog
        ref={dialog}
        aria-labelledby="unsaved-title"
        onCancel={(e) => {
          e.preventDefault();
          keep();
        }}
      >
        <h2 id="unsaved-title">Discard unsaved changes?</h2>
        <p>Your record has unsaved edits.</p>
        <button autoFocus onClick={keep}>
          Keep editing
        </button>{" "}
        <button onClick={discard}>Discard changes</button>
      </dialog>
      {!row && a.feedback}
    </>
  );
}
