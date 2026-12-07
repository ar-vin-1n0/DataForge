import NotificationPreferences from "../notifications/NotificationPreferences";
import { useStudio } from "../../app/context";
import { api, setAccess, queryClient } from "../../api/client";
import { Collection, Panel, useAction } from "../../components/ui";
import ActionForm from "../../components/ActionForm";
export default function Settings() {
  const { ws, root, user, prefs, can } = useStudio(),
    a = useAction();
  return (
    <>
      <Panel title="Appearance and interface">
        <ActionForm
          label="Save preferences"
          fields={[
            {
              key: "theme",
              label: "Theme",
              options: ["light", "dark"],
              initial: prefs.theme,
            },
            {
              key: "density",
              label: "Table density",
              options: ["comfortable", "compact"],
              initial: prefs.density,
            },
            {
              key: "interface",
              label: "Pipeline editor",
              options: ["basic", "advanced"],
              initial: prefs.interface,
            },
            {
              key: "mode",
              label: "Workspace experience",
              options: ["personal", "business"],
              initial: prefs.mode,
            },
          ]}
          submit={(v) => api("/users/me/preferences", "PUT", v)}
        />
      </Panel>
      <NotificationPreferences />
      <Panel title="Profile">
        <p>{user.email}</p>
        <ActionForm
          label="Update name"
          fields={[
            {
              key: "full_name",
              label: "Full name",
              initial: user.full_name || "",
            },
          ]}
          submit={(v) => api("/users/me", "PATCH", v)}
        />
        <details>
          <summary>Change password</summary>
          <ActionForm
            label="Change password and sign out"
            fields={[
              {
                key: "current_password",
                label: "Current password",
                type: "password",
              },
              { key: "new_password", label: "New password", type: "password" },
            ]}
            submit={async (v) => {
              await api("/users/me/change-password", "POST", v);
              setAccess("");
              queryClient.clear();
              window.dispatchEvent(new Event("session-ended"));
            }}
          />
        </details>
      </Panel>
      <Panel title="Signed-in devices">
        <Collection
          path="/auth/sessions"
          fields={["user_agent", "last_used_at", "expires_at"]}
          action={(r) => (
            <button
              onClick={() =>
                a.run(
                  () => api("/auth/sessions/" + r.id, "DELETE"),
                  "Session revoked",
                )
              }
            >
              Revoke
            </button>
          )}
        />
      </Panel>
      {(can("workspace:update") || can("workspace:restore")) && (
        <Panel title="Workspace settings">
          {can("workspace:update") && (
            <ActionForm
              label="Rename workspace"
              fields={[
                { key: "name", label: "Workspace name", initial: ws.name },
              ]}
              submit={(v) => api(root, "PATCH", v)}
            />
          )}
          <ActionForm
            label={ws.is_archived ? "Restore workspace" : "Archive workspace"}
            confirm="Change this workspace’s archive status?"
            submit={() =>
              api(root + (ws.is_archived ? "/restore" : "/archive"), "POST")
            }
          />
        </Panel>
      )}
      {a.feedback}
    </>
  );
}
