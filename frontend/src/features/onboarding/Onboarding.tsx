import { useState } from "react";
import { Building2, UserRound, Layers3 } from "lucide-react";
import { api } from "../../api/client";
import { Field, useAction } from "../../components/ui";
export default function Onboarding() {
  const [mode, set] = useState("personal");
  const a = useAction();
  return (
    <main className="setup">
      <div className="brand">
        <Layers3 />
        DataForge
      </div>
      <section className="panel">
        <h1>Set up your workspace</h1>
        <p>
          Choose how you’ll use DataForge. You can change your preferences
          later.
        </p>
        <div className="choices">
          {[
            ["personal", UserRound],
            ["business", Building2],
          ].map(([v, I]: any) => (
            <button key={v} aria-pressed={v === mode} onClick={() => set(v)}>
              <I />
              {v === "personal" ? "Personal" : "Business"}
            </button>
          ))}
        </div>
        <form
          key={mode}
          onSubmit={(e) => {
            e.preventDefault();
            const data = Object.fromEntries(new FormData(e.currentTarget));
            void a.run(
              () => api("/users/me/onboarding", "POST", { mode, ...data }),
              "",
            );
          }}
        >
          <Field label="Organization name">
            <input
              name="organization"
              required
              defaultValue={mode === "personal" ? "Personal organization" : ""}
            />
          </Field>
          <Field label="Workspace name">
            <input
              required
              name="workspace"
              defaultValue={mode === "personal" ? "My workspace" : ""}
            />
          </Field>
          <button className="primary" disabled={a.busy}>
            Create workspace
          </button>
        </form>
        <details>
          <summary>Join with an invitation</summary>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void a.run(
                () =>
                  api(
                    "/invitations/accept",
                    "POST",
                    Object.fromEntries(new FormData(e.currentTarget)),
                  ),
                "Invitation accepted",
              );
            }}
          >
            <Field label="Invitation token">
              <input name="token" required />
            </Field>
            <button>Accept invitation</button>
          </form>
        </details>
        {a.feedback}
      </section>
    </main>
  );
}
