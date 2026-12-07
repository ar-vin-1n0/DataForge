import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Package, Users, Receipt } from "lucide-react";
import { api } from "../../api/client";
import { useStudio } from "../../app/context";
import { Field, useAction } from "../../components/ui";
const templates = [
  {
    name: "Inventory cleanup",
    file: "inventory.csv",
    type: "Operations",
    icon: Package,
    description: "Find duplicate products and missing stock counts.",
  },
  {
    name: "Customer directory",
    file: "customers.json",
    type: "Sales",
    icon: Users,
    description: "Explore customer records and segment by region.",
  },
  {
    name: "Expense ledger",
    file: "transactions.xlsx",
    type: "Finance",
    icon: Receipt,
    description: "Import a spreadsheet and review transaction totals.",
  },
];
export default function TemplateGalleryPage() {
  const { root, ws, can } = useStudio(),
    nav = useNavigate(),
    [type, set] = useState("All");
  const a = useAction();
  return (
    <>
      <Field label="Category">
        <select value={type} onChange={(e) => set(e.target.value)}>
          {["All", "Operations", "Sales", "Finance"].map((v) => (
            <option key={v}>{v}</option>
          ))}
        </select>
      </Field>
      <div className="cards">
        {templates
          .filter((t) => type === "All" || t.type === type)
          .map((t) => (
            <article className="panel" key={t.name}>
              <i>
                <t.icon />
              </i>
              <h2>{t.name}</h2>
              <p>{t.description}</p>
              <a href={"/sample-data/" + t.file} download>
                Download sample
              </a>
              {can("dataset:create") && (
                <button
                  className="primary"
                  disabled={a.busy}
                  onClick={() =>
                    a.run(async () => {
                      const r = await fetch("/sample-data/" + t.file);
                      if (!r.ok) throw Error("Sample unavailable");
                      const f = new FormData();
                      f.set("file", await r.blob(), t.file);
                      f.set("name", t.name);
                      const d = await api(
                        root + "/datasets/uploads",
                        "POST",
                        f,
                      );
                      nav("/w/" + ws.id + "/datasets/" + d.dataset_id);
                    }, "")
                  }
                >
                  Use template
                </button>
              )}
            </article>
          ))}
      </div>
      {a.feedback}
    </>
  );
}
