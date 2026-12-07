import GettingStartedChecklist from "../onboarding/GettingStartedChecklist";
import QuickActionsPanel from "../quick-actions/QuickActionsPanel";
import {
  Database,
  Workflow,
  Activity,
  UploadCloud,
  ArrowUpRight,
  LayoutGrid,
} from "lucide-react";
import { Link } from "react-router-dom";
import { useStudio } from "../../app/context";
import {
  useData,
  Panel,
  Empty,
  ErrorText,
  Collection,
} from "../../components/ui";
export default function Dashboard() {
  const { root, ws, can, prefs } = useStudio();
  const info = useData(root + "/overview"),
    ds = useData<any[]>(root + "/datasets?limit=5&order=recent");
  const base = "/w/" + ws.id;
  return (
    <>
      <div className="heading">
        <div>
          <div className="crumb">Workspace / Overview</div>
          <h1>Workspace overview</h1>
          <p>{ws.name}</p>
        </div>
        {can("dataset:create") && (
          <Link className="button primary" to={base + "/datasets?import=1"}>
            <UploadCloud size={17} /> Import data
          </Link>
        )}
      </div>
      <ErrorText error={info.error} />
      <div className="metrics">
        {[
          ["Datasets", Database, "datasets"],
          ["Pipelines", Workflow, "pipelines"],
          ["Job runs", Activity, "jobs"],
        ].map(([label, Icon, key]: any) => (
          <Link to={base + "/" + key} key={key}>
            <span>
              <Icon size={19} />
              {label}
            </span>
            <strong>{info.data?.[key] ?? "—"}</strong>
            <ArrowUpRight size={15} />
          </Link>
        ))}
      </div>
      {info.data?.datasets === 0 && <GettingStartedChecklist />}
      <QuickActionsPanel />
      <div className="dashcols">
        <Panel
          title="Recent datasets"
          action={<Link to={base + "/datasets"}>View all →</Link>}
        >
          <ErrorText error={ds.error} />
          {ds.data?.length ? (
            ds.data.map((d) => (
              <Link className="item" key={d.id} to={base + "/datasets/" + d.id}>
                <i>
                  <Database />
                </i>
                <b>{d.name}</b>
                <small>{new Date(d.created_at).toLocaleDateString()}</small>
              </Link>
            ))
          ) : (
            <Empty>Imported datasets will appear here.</Empty>
          )}
        </Panel>
        <Panel title="Quick actions">
          {[
            [LayoutGrid, "Explore templates", "templates"],
            [Workflow, "Build a pipeline", "pipelines"],
            [
              prefs.mode === "business" ? Activity : Database,
              prefs.mode === "business"
                ? "Manage your team"
                : "Explore datasets",
              prefs.mode === "business" ? "team" : "datasets",
            ],
          ].map(([Icon, l, to]: any) => (
            <Link key={to} className="item" to={base + "/" + to}>
              <i>
                <Icon />
              </i>
              {l}
              <ArrowUpRight size={14} />
            </Link>
          ))}
        </Panel>
      </div>
      <Panel
        title="Recent job runs"
        action={<Link to={base + "/jobs"}>View all →</Link>}
      >
        <Collection
          path={root + "/jobs"}
          fields={["kind", "status", "progress", "created_at"]}
        />
      </Panel>
    </>
  );
}
