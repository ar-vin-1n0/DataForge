import { api } from "../../api/client";
import { Panel, useData, useAction, ErrorText } from "../../components/ui";
export default function NotificationPreferences() {
  const prefs = useData<string[]>("/users/me/muted-alerts"),
    a = useAction();
  return (
    <Panel title="In-app alerts">
      <ErrorText error={prefs.error} />
      {prefs.data &&
        ["quality", "job", "pipeline"].map((k) => (
          <label key={k} className="item">
            <input
              type="checkbox"
              disabled={a.busy}
              checked={!prefs.data!.includes(k)}
              onChange={(e) => {
                const next = e.target.checked
                  ? prefs.data!.filter((x) => x !== k)
                  : [...prefs.data!, k];
                void a.run(
                  () => api("/users/me/muted-alerts", "PUT", next),
                  "Alert settings saved",
                );
              }}
            />
            {k === "quality"
              ? "Data quality alerts"
              : k === "job"
                ? "Job outcomes"
                : "Pipeline alerts"}
          </label>
        ))}
      {a.feedback}
    </Panel>
  );
}
