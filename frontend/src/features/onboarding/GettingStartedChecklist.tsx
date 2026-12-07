import { Link } from "react-router-dom";
import { useStudio } from "../../app/context";
export default function GettingStartedChecklist() {
  const { ws, can } = useStudio();
  const base = "/w/" + ws.id;
  return (
    <section className="panel">
      <h2>Start your first dataset</h2>
      <ol>
        <li>
          {can("dataset:create") ? (
            <Link to={base + "/datasets?import=1"}>Import a file</Link>
          ) : (
            "Ask a teammate to import a dataset"
          )}{" "}
          or explore a <Link to={base + "/templates"}>sample template</Link>.
        </li>
        <li>
          Open the dataset to inspect its records and run a quality check.
        </li>
        <li>Preview a transformation and save the cleaned copy.</li>
      </ol>
    </section>
  );
}
