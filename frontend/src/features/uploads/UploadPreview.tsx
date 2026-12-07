import { useEffect, useState } from "react";
import { api } from "../../api/client";
import { Field, Table, Busy, ErrorText } from "../../components/ui";
export default function UploadPreview({
  file,
  path,
  sheet,
  setSheet,
}: {
  file: File;
  path: string;
  sheet: string;
  setSheet: (s: string) => void;
}) {
  const [result, set] = useState<any>(null),
    [error, err] = useState("");
  useEffect(() => {
    let active = true;
    set(null);
    err("");
    const f = new FormData();
    f.set("file", file);
    if (sheet) f.set("sheet", sheet);
    api(path + "/datasets/upload-preview", "POST", f)
      .then((r) => {
        if (active) set(r);
      })
      .catch((e) => {
        if (active) err(e.message);
      });
    return () => {
      active = false;
    };
  }, [file, sheet, path]);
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
      <Table fields={Object.keys(result.columns)} rows={result.records} />
    </section>
  );
}
