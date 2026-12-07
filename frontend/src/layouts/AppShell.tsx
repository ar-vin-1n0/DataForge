import { useDebounce } from "../hooks/useDebounce";
import { useSearchShortcut } from "../hooks/useKeyboardShortcut";
import { lazy, Suspense, useState } from "react";
import { NavLink, Routes, Route, useNavigate } from "react-router-dom";
import {
  Layers3,
  PanelLeft,
  House,
  Database,
  Workflow,
  Activity,
  Plug,
  Users,
  Bell,
  Settings,
  LogOut,
  Search,
  BookOpen,
  ShieldCheck,
  LayoutGrid,
} from "lucide-react";
import { useStudio, type Workspace } from "../app/context";
import Dashboard from "../features/dashboard/Dashboard";
import DatasetList from "../features/datasets/DatasetList";
import DatasetPage from "../features/datasets/DatasetPage";

import Operations from "../features/operations/Operations";
import { Busy, ErrorText, useData } from "../components/ui";
const Pipelines = lazy(() => import("../features/pipelines/Pipelines"));
const items = [
  ["", "Overview", House],
  ["datasets", "Datasets", Database],
  ["templates", "Templates", LayoutGrid],
  ["pipelines", "Pipelines", Workflow],
  ["jobs", "Job runs", Activity],
  ["integrations", "Integrations", Plug],
  ["team", "Team", Users],
  ["monitoring", "Monitoring", ShieldCheck],
  ["notifications", "Inbox", Bell],
  ["settings", "Settings", Settings],
  ["help", "Help", BookOpen],
] as const;
export default function AppShell({
  spaces,
  change,
  logout,
}: {
  spaces: Workspace[];
  change: (id: string) => void;
  logout: () => void;
}) {
  const { ws, user, root, can } = useStudio(),
    nav = useNavigate();
  const [collapsed, set] = useState(false),
    [search, q] = useState("");
  useSearchShortcut();
  const query = useDebounce(search.trim());
  const results = useData<any[]>(
    root + "/search?q=" + encodeURIComponent(query),
    !!query,
  );
  const base = "/w/" + ws.id;
  return (
    <div className={"shell " + (collapsed ? "collapsed" : "")}>
      <aside className="sidebar">
        <div className="brand">
          <Layers3 />
          <span>DataForge</span>
        </div>
        <label className="switch">
          <span>Workspace</span>
          <select
            aria-label="Active workspace"
            value={ws.id}
            onChange={(e) => change(e.target.value)}
          >
            {spaces.map((w) => (
              <option key={w.id} value={w.id}>
                {w.name}
              </option>
            ))}
          </select>
        </label>
        <nav>
          {items
            .filter(([k]) => k !== "monitoring" || can("workspace:update"))
            .map(([k, l, I]) => (
              <NavLink title={l} key={k} end={!k} to={base + "/" + k}>
                <I size={18} />
                <span>{l}</span>
              </NavLink>
            ))}
        </nav>
        <button className="logout" onClick={logout} title="Sign out">
          <LogOut size={18} />
          <span>Sign out</span>
        </button>
      </aside>
      <div className="frame">
        <header className="top">
          <button
            aria-label="Toggle navigation"
            onClick={() => set(!collapsed)}
          >
            <PanelLeft size={18} />
          </button>
          <span>{ws.name}</span>
          <div className="searchbox">
            <Search size={16} />
            <input
              aria-label="Search workspace"
              placeholder="Search this workspace"
              value={search}
              onChange={(e) => q(e.target.value)}
            />
            {search.trim() && (
              <div className="results">
                <ErrorText error={results.error} />
                {results.data?.length === 0
                  ? "No matches"
                  : query === search.trim() &&
                    results.data?.map((r) => (
                      <button
                        key={r.id}
                        onClick={() => {
                          q("");
                          nav(
                            base +
                              (r.kind === "dataset"
                                ? "/datasets/" + r.id
                                : "/pipelines/" + r.id),
                          );
                        }}
                      >
                        {r.name}
                        <small>{r.kind}</small>
                      </button>
                    ))}
              </div>
            )}
          </div>
          <span className="avatar" title={user.email}>
            {user.username.slice(0, 2).toUpperCase()}
          </span>
        </header>
        <main className="content">
          <Routes>
            <Route index element={<Dashboard />} />
            <Route path="datasets" element={<DatasetList />} />
            <Route path="datasets/:id/*" element={<DatasetPage />} />
            <Route
              path="pipelines/:pid?"
              element={
                <Suspense fallback={<Busy />}>
                  <Pipelines />
                </Suspense>
              }
            />
            {items
              .slice(2)
              .filter(([k]) => k !== "pipelines")
              .map(([k, l]) => (
                <Route
                  key={k}
                  path={k}
                  element={<Operations key={k} page={k} title={l} />}
                />
              ))}
            <Route path="*" element={<h1>Page not found</h1>} />
          </Routes>
        </main>
      </div>
    </div>
  );
}
