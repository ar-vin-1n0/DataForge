import { useState } from "react";
import { useStudio } from "../../app/context";
import { download } from "../../api/client";
import { Field, useAction } from "../../components/ui";
export default function ConvertFileWizard({
  id,
  name,
}: {
  id: string;
  name: string;
}) {
  const { root } = useStudio(),
    [fmt, set] = useState("csv"),
    a = useAction();
  return (
    <>
      <Field label="Download format">
        <select value={fmt} onChange={(e) => set(e.target.value)}>
          {["csv", "xlsx", "json"].map((f) => (
            <option key={f}>{f}</option>
          ))}
        </select>
      </Field>
      <button
        disabled={a.busy}
        className="primary"
        onClick={() =>
          a.run(
            () =>
              download(
                root + "/datasets/" + id + "/draft/export?format=" + fmt,
                name + "." + fmt,
              ),
            "Downloaded",
          )
        }
      >
        Download draft
      </button>
      {a.feedback}
    </>
  );
}
