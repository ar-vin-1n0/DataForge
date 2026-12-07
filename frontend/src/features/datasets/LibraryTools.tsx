import { useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../../api/client";
import { useStudio } from "../../app/context";
import { useData, useAction, ErrorText } from "../../components/ui";
import ActionForm from "../../components/ActionForm";
export default function LibraryTools({
  path,
  name,
}: {
  path: string;
  name: string;
}) {
  const { ws, can } = useStudio(),
    nav = useNavigate(),
    tags = useData<string[]>(path + "/tags"),
    a = useAction();
  useEffect(() => {
    void api(path + "/visit", "PUT").catch(() => {});
  }, [path]);
  return (
    <details>
      <summary>Organize dataset</summary>
      <button
        onClick={() =>
          a.run(() => api(path + "/favorite", "PUT"), "Added to favorites")
        }
      >
        Add to favorites
      </button>
      <ErrorText error={tags.error} />
      {tags.data?.map((t) => (
        <span key={t} className="tag">
          {t}
          {can("dataset:update") && (
            <button
              aria-label={"Remove " + t}
              onClick={() =>
                a.run(
                  () =>
                    api(path + "/tags?name=" + encodeURIComponent(t), "DELETE"),
                  "Tag removed",
                )
              }
            >
              ×
            </button>
          )}
        </span>
      ))}
      {can("dataset:update") && (
        <ActionForm
          label="Add tag"
          fields={[{ key: "name", label: "Tag name" }]}
          submit={(v) => api(path + "/tags", "PUT", v)}
        />
      )}{" "}
      {can("dataset:create") && (
        <ActionForm
          label="Duplicate draft"
          fields={[{ key: "name", label: "Copy name" }]}
          submit={async (v) =>
            nav(
              "/w/" +
                ws.id +
                "/datasets/" +
                (await api(path + "/duplicate", "POST", v)).id,
            )
          }
        />
      )}{" "}
      {can("dataset:update") && (
        <ActionForm
          key={name}
          label="Rename dataset"
          fields={[{ key: "name", label: "Dataset name", initial: name }]}
          submit={(v) => api(path, "PATCH", { ...v, expected_name: name })}
        />
      )}
      {can("dataset:delete") && (
        <ActionForm
          label="Delete dataset"
          confirm={
            "Permanently delete " + name + " and its published versions?"
          }
          submit={async () => {
            await api(path, "DELETE");
            nav("/w/" + ws.id + "/datasets");
          }}
        />
      )}
      {a.feedback}
    </details>
  );
}
