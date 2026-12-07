import { Field, useAction } from "./ui";
export type Input = {
  key: string;
  label: string;
  type?: "password" | "number" | "email" | "json";
  options?: string[];
  initial?: string;
  optional?: boolean;
  min?: number;
  max?: number;
};
export default function ActionForm({
  fields = [],
  label,
  submit,
  confirm,
  children,
}: {
  fields?: Input[];
  label: string;
  submit: (v: Record<string, any>) => Promise<unknown>;
  confirm?: string;
  children?: React.ReactNode;
}) {
  const a = useAction();
  return (
    <form
      className="actionform"
      onSubmit={(e) => {
        e.preventDefault();
        const form = e.currentTarget;
        const raw = Object.fromEntries(new FormData(form));
        if (confirm && !window.confirm(confirm)) return;
        void a.run(async () => {
          const data: Record<string, any> = {};
          for (const f of fields) {
            if (!raw[f.key] && f.optional) continue;
            data[f.key] =
              f.type === "json"
                ? JSON.parse(String(raw[f.key]))
                : f.type === "number"
                  ? Number(raw[f.key])
                  : raw[f.key];
          }
          await submit(data);
        }, "Done");
      }}
    >
      {fields.map((f) => (
        <Field key={f.key} label={f.label}>
          {f.options ? (
            <select
              name={f.key}
              defaultValue={f.initial}
              required={!f.optional}
            >
              {f.options.map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          ) : f.type === "json" ? (
            <textarea
              name={f.key}
              rows={4}
              required={!f.optional}
              defaultValue={f.initial}
            />
          ) : (
            <input
              type={f.type || "text"}
              name={f.key}
              required={!f.optional}
              defaultValue={f.initial}
              min={f.min}
              max={f.max}
            />
          )}
        </Field>
      ))}
      {children}
      <button className="primary" disabled={a.busy}>
        {a.busy ? "Working…" : label}
      </button>
      {a.feedback}
    </form>
  );
}
