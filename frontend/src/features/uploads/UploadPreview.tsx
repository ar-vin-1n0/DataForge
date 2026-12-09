import { useEffect, useState } from "react";
import { api } from "../../api/client";
import { Field, Table, Busy, ErrorText } from "../../components/ui";
export default function UploadPreview({
  file,
  path,
  sheet,
  setSheet,
  identifier,
  setIdentifier,
  ready,
}: {
  identifier: string;
  setIdentifier: (v: string) => void;
  ready: (v: boolean) => void;
  file: File;
  path: string;
  sheet: string;
  setSheet: (s: string) => void;
}) {
  const [result, set] = useState<any>(null),
    [error, err] = useState("");
  useEffect(() => {
    let active = true;
    ready(false);
    set(null);
    err("");
    const f = new FormData();
    f.set("file", file);
    if (identifier) f.set("identifier", identifier);
    if (sheet) f.set("sheet", sheet);
    api(path + "/datasets/upload-preview", "POST", f)
      .then((r) => {
        if (active) {
          set(r);
          ready(true);
        }
      })
      .catch((e) => {
        if (active) err(e.message);
      });
    return () => {
      active = false;
    };
  }, [file, sheet, path, identifier, ready]);
  if (error) return <ErrorText error={error} />;
  if (!result) return <Busy />;
  return (
    <section>
      <h3>File preview · {result.total} rows</h3>
      {result.sheets.length > 0 && (
        <Field label="Worksheet">
          <select
            value={sheet || result.sheets[0]}
            onChange={(e) => setSheet(e.target.value)}
          >
            {result.sheets.map((s: string) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </Field>
      )}
      <Field label="Identifier column">
        <select
          value={identifier}
          onChange={(e) => setIdentifier(e.target.value)}
        >
          <option value="">None</option>
          {Object.keys(result.columns).map((c) => (
            <option key={c}>{c}</option>
          ))}
        </select>
      </Field>
      <p>
        Detected columns:{" "}
        {Object.entries(result.columns)
          .map(([name, type]) => name + " (" + type + ")")
          .join(", ")}
      </p>
      <Table fields={Object.keys(result.columns)} rows={result.records} />
    </section>
  );
}
