import {
  useState,
  useId,
  cloneElement,
  isValidElement,
  type ReactNode,
  type ReactElement,
} from "react";
import { useQuery } from "@tanstack/react-query";
import { Inbox, AlertCircle, LoaderCircle } from "lucide-react";
import { api, queryClient } from "../api/client";
export function useData<T = any>(path: string, enabled = true, poll = false) {
  return useQuery<T>({
    queryKey: [path],
    queryFn: () => api<T>(path),
    enabled,
    refetchInterval: poll ? 4000 : false,
  });
}
export function ErrorText({ error }: { error: unknown }) {
  return error ? (
    <p role="alert" className="error">
      <AlertCircle size={16} />
      {error instanceof Error ? error.message : String(error)}
    </p>
  ) : null;
}
export function Empty({ children }: { children: ReactNode }) {
  return (
    <div className="empty">
      <Inbox size={25} />
      <span>{children}</span>
    </div>
  );
}
export function Busy() {
  return (
    <p role="status" className="busy">
      <LoaderCircle size={16} />
      Loading…
    </p>
  );
}
export function Panel({
  title,
  children,
  action,
}: {
  title: string;
  children: ReactNode;
  action?: ReactNode;
}) {
  return (
    <section className="panel">
      <header>
        <h2>{title}</h2>
        {action}
      </header>
      {children}
    </section>
  );
}
export function Field({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  const id = useId();
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      {isValidElement(children)
        ? cloneElement(children as ReactElement<{ id: string }>, { id })
        : children}
    </div>
  );
}
export function useAction() {
  const [busy, setBusy] = useState(false),
    [error, err] = useState(""),
    [notice, msg] = useState("");
  async function run(fn: () => Promise<unknown>, success = "Saved") {
    setBusy(true);
    err("");
    msg("");
    try {
      await fn();
      await queryClient.invalidateQueries();
      msg(success);
    } catch (e) {
      err((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return {
    busy,
    run,
    feedback: (
      <>
        <ErrorText error={error} />
        {notice && (
          <p className="notice" role="status">
            {notice}
          </p>
        )}
      </>
    ),
  };
}
export function human(v: string) {
  return v.replace(/[_:.-]/g, " ").replace(/^./, (c) => c.toUpperCase());
}
export function display(v: unknown): string {
  if (v == null) return "—";
  if (typeof v === "object") return JSON.stringify(v);
  if (typeof v === "string" && /^\d{4}-\d\d-\d\dT/.test(v))
    return new Date(v).toLocaleString();
  return String(v);
}
export function Table({
  rows,
  fields,
  action,
}: {
  rows: any[];
  fields: string[];
  action?: (r: any) => ReactNode;
}) {
  if (!rows.length) return <Empty>No entries yet</Empty>;
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            {fields.map((f) => (
              <th key={f}>{human(f)}</th>
            ))}
            {action && <th>Actions</th>}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={r.id || i}>
              {fields.map((f) => (
                <td key={f}>
                  {f === "status" ? (
                    <span className={"status status-" + r[f]}>
                      {display(r[f])}
                    </span>
                  ) : (
                    display(r[f])
                  )}
                </td>
              ))}
              {action && <td>{action(r)}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
export function Collection({
  path,
  fields,
  action,
  poll = false,
}: {
  path: string;
  fields: string[];
  action?: (r: any) => ReactNode;
  poll?: boolean;
}) {
  const [page, set] = useState(0);
  const q = useData<any[]>(
    path + (path.includes("?") ? "&" : "?") + "limit=26&offset=" + page * 25,
    true,
    poll,
  );
  return (
    <>
      <ErrorText error={q.error} />
      {q.isPending ? (
        <Busy />
      ) : (
        q.data && (
          <Table rows={q.data.slice(0, 25)} fields={fields} action={action} />
        )
      )}
      <Pager page={page} set={set} more={(q.data?.length ?? 0) > 25} />
    </>
  );
}
export function Pager({
  page,
  set,
  more,
}: {
  page: number;
  set: (n: number) => void;
  more: boolean;
}) {
  return (
    <div className="pager">
      <button disabled={!page} onClick={() => set(page - 1)}>
        Previous
      </button>
      <span>Page {page + 1}</span>
      <button disabled={!more} onClick={() => set(page + 1)}>
        Next
      </button>
    </div>
  );
}
