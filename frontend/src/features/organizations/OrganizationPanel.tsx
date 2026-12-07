import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, queryClient } from "../../api/client";
import { useStudio } from "../../app/context";
import { useData, Field, Table, ErrorText } from "../../components/ui";
import ActionForm from "../../components/ActionForm";
export default function OrganizationPanel() {
  const { ws } = useStudio(),
    orgs = useData<any[]>("/organizations?limit=100"),
    [id, choose] = useState(ws.organization_id),
    nav = useNavigate(),
    org = "/organizations/" + id,
    grants = useData<string[]>(org + "/permissions"),
    spaces = useData<any[]>(org + "/workspaces?limit=100");

  return (
    <details>
      <summary>Manage organizations and workspaces</summary>
      <ErrorText error={orgs.error || grants.error || spaces.error} />
      <Field label="Organization">
        <select value={id} onChange={(e) => choose(e.target.value)}>
          {orgs.data?.map((o) => (
            <option key={o.id} value={o.id}>
              {o.name}
            </option>
          ))}
        </select>
      </Field>
      <Table
        rows={spaces.data || []}
        fields={["name", "is_archived"]}
        action={(w) => (
          <button onClick={() => nav("/w/" + w.id)}>Switch workspace</button>
        )}
      />
      <ActionForm
        label="Create organization"
        fields={[
          { key: "name", label: "New organization name" },
          { key: "slug", label: "Organization URL slug" },
        ]}
        submit={async (v) =>
          choose((await api("/organizations", "POST", v)).id)
        }
      />
      {grants.data?.includes("workspace:create") && (
        <ActionForm
          label="Create a workspace here"
          fields={[
            { key: "name", label: "Workspace name" },
            { key: "slug", label: "Workspace URL slug" },
          ]}
          submit={async (v) => {
            const w = await api(org + "/workspaces", "POST", v);
            await queryClient.invalidateQueries({ queryKey: ["workspaces"] });
            nav("/w/" + w.id);
          }}
        />
      )}
      {grants.data?.includes("organization:members") && (
        <>
          <ActionForm
            label="Invite to organization"
            fields={[
              { key: "email", label: "Member email", type: "email" },
              {
                key: "organization_role",
                label: "Organization role",
                options: grants.data.includes("organization:owners")
                  ? ["member", "admin", "owner"]
                  : ["member"],
              },
            ]}
            submit={(v) =>
              api("/invitations", "POST", { ...v, organization_id: id })
            }
          />
          <p>
            After the recipient accepts the organization invitation, invite them
            to a workspace.
          </p>
        </>
      )}
      {grants.data?.includes("organization:transfer") && (
        <ActionForm
          label="Transfer ownership"
          confirm="Transfer ownership to this organization member?"
          fields={[{ key: "successor_id", label: "Successor member ID" }]}
          submit={(v) => api(org + "/transfer-ownership", "POST", v)}
        />
      )}
    </details>
  );
}
