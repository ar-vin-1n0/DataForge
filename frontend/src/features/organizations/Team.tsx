import OrganizationPanel from "./OrganizationPanel";
import { useState } from "react";
import { useStudio } from "../../app/context";
import { api } from "../../api/client";
import { Panel, Collection, useData, useAction } from "../../components/ui";
import ActionForm from "../../components/ActionForm";
export default function Team() {
  const { ws, root, can } = useStudio(),
    org = "/organizations/" + ws.organization_id,
    perms = useData<string[]>(org + "/permissions"),
    [member, m] = useState<any>(null);
  const a = useAction();
  const roles = ["viewer", "contributor", "editor", "admin"];
  return (
    <>
      <Panel title="Workspace members">
        <Collection
          path={root + "/members"}
          fields={["user_id", "role"]}
          action={
            can("member:manage")
              ? (r) => <button onClick={() => m(r)}>Manage</button>
              : undefined
          }
        />
        {member && (
          <>
            <ActionForm
              key={member.user_id}
              label="Update role"
              fields={[
                {
                  key: "role",
                  label: "Role",
                  options: roles,
                  initial: member.role,
                },
              ]}
              submit={async (v) => {
                await api(root + "/members/" + member.user_id, "PATCH", v);
                m(null);
              }}
            />
            <button
              onClick={() => {
                if (confirm("Remove this workspace member?"))
                  void a.run(async () => {
                    await api(root + "/members/" + member.user_id, "DELETE");
                    m(null);
                  });
              }}
            >
              Remove member
            </button>
          </>
        )}
      </Panel>
      {can("member:manage") && (
        <Panel title="Invite a teammate">
          <ActionForm
            label="Send invitation"
            fields={[
              { key: "email", label: "Email", type: "email" },
              {
                key: "workspace_role",
                label: "Workspace role",
                options: roles,
              },
            ]}
            submit={(v) =>
              api("/invitations", "POST", {
                ...v,
                organization_id: ws.organization_id,
                workspace_id: ws.id,
              })
            }
          />
          <Collection
            path={root + "/invitations"}
            fields={["email", "workspace_role", "status"]}
            action={(r) =>
              r.status === "pending" && (
                <button
                  onClick={() =>
                    a.run(
                      () => api("/invitations/" + r.id, "DELETE"),
                      "Invitation revoked",
                    )
                  }
                >
                  Revoke
                </button>
              )
            }
          />
        </Panel>
      )}
      <Panel title="Join an invited workspace">
        <ActionForm
          label="Accept invitation"
          fields={[{ key: "token", label: "Invitation token" }]}
          submit={(v) => api("/invitations/accept", "POST", v)}
        />
      </Panel>
      <Panel title="Organization">
        <OrganizationPanel />
        <Collection path={org + "/members"} fields={["user_id", "role"]} />
        {perms.data?.includes("workspace:create") && (
          <details>
            <summary>Create workspace</summary>
            <ActionForm
              label="Create workspace"
              fields={[
                { key: "name", label: "Workspace name" },
                { key: "slug", label: "URL slug" },
              ]}
              submit={(v) => api(org + "/workspaces", "POST", v)}
            />
          </details>
        )}
        {perms.data?.includes("organization:update") && (
          <details>
            <summary>Rename organization</summary>
            <ActionForm
              label="Update organization"
              fields={[{ key: "name", label: "Organization name" }]}
              submit={(v) => api(org, "PATCH", v)}
            />
          </details>
        )}
      </Panel>
      {a.feedback}
    </>
  );
}
