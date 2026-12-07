import { useEffect, useState } from "react";
import { api, csrf, queryClient, refresh, setAccess } from "../api/client";
import { Busy, ErrorText, useData } from "../components/ui";
import AuthPage from "../features/auth/AuthPage";
import Onboarding from "../features/onboarding/Onboarding";
import { Studio, type Prefs, type Workspace } from "./context";
import AppShell from "../layouts/AppShell";
import {
  useNavigate,
  useParams,
  Routes,
  Route,
  Navigate,
} from "react-router-dom";
async function allWorkspaces() {
  const items: Workspace[] = [];
  for (let offset = 0; ; offset += 100) {
    const page = await api<Workspace[]>(
      "/workspaces?limit=100&offset=" + offset,
    );
    items.push(...page);
    if (page.length < 100) return items;
  }
}
import { useQuery } from "@tanstack/react-query";
function Session({ exit }: { exit: () => void }) {
  const me = useData("/auth/me"),
    ws = useQuery({ queryKey: ["workspaces"], queryFn: allWorkspaces }),
    prefs = useData<Prefs>("/users/me/preferences");
  const { wid } = useParams();
  const nav = useNavigate();
  const selected = ws.data?.find((w) => w.id === wid);
  const root = "/workspaces/" + wid;
  const perms = useData<string[]>(root + "/permissions", !!selected);
  useEffect(() => {
    document.documentElement.dataset.theme = prefs.data?.theme || "light";
    document.documentElement.dataset.density =
      prefs.data?.density || "comfortable";
  }, [prefs.data]);
  const err = me.error || ws.error || prefs.error || perms.error;
  if (err)
    return (
      <main className="setup">
        <ErrorText error={err} />
        <button onClick={() => queryClient.invalidateQueries()}>Retry</button>
        <button onClick={exit}>Sign out</button>
      </main>
    );
  if (!ws.data || !me.data || !prefs.data) return <Busy />;
  if (!ws.data.length) return <Onboarding />;
  if (wid && !selected)
    return (
      <main className="setup">
        <h1>Workspace unavailable</h1>
        <p>Your account cannot open this workspace.</p>
        <button onClick={() => nav("/w/" + ws.data[0].id)}>
          Open my workspace
        </button>
      </main>
    );
  if (!selected) return <Navigate to={"/w/" + ws.data[0].id} replace />;
  if (!perms.data) return <Busy />;
  return (
    <Studio.Provider
      value={{
        ws: selected,
        root,
        user: me.data,
        prefs: prefs.data,
        can: (p) => perms.data.includes(p),
      }}
    >
      <AppShell
        key={wid}
        spaces={ws.data}
        change={(id) => nav("/w/" + id)}
        logout={exit}
      />
    </Studio.Provider>
  );
}
export default function App() {
  const [ready, set] = useState<boolean | null>(null),
    [error, err] = useState("");
  function clear() {
    setAccess("");
    queryClient.clear();
    set(false);
  }
  useEffect(() => {
    refresh()
      .then(set)
      .catch((e) => err(e.message));
    window.addEventListener("session-ended", clear);
    return () => window.removeEventListener("session-ended", clear);
  }, []);
  async function exit() {
    try {
      if (csrf()) await api("/auth/logout", "POST");
      clear();
    } catch (e) {
      err((e as Error).message);
    }
  }
  if (error)
    return (
      <main className="setup">
        <ErrorText error={error} />
        <button onClick={() => location.reload()}>Retry</button>
      </main>
    );
  if (ready === null) return <Busy />;
  if (!ready)
    return (
      <AuthPage
        done={() => {
          queryClient.clear();
          set(true);
        }}
      />
    );
  return (
    <Routes>
      <Route path="/w/:wid/*" element={<Session exit={exit} />} />
      <Route path="*" element={<Session exit={exit} />} />
    </Routes>
  );
}
