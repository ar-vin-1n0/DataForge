import { useState } from "react";
import {
  ReactFlow,
  MiniMap,
  Controls,
  Background,
  MarkerType,
  type NodeChange,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import type { Node } from "./pipelines.types";
import { validate } from "./pipelineValidation";
import { ErrorText } from "../../components/ui";
export default function PipelineCanvas({
  steps,
  change,
}: {
  steps: Node[];
  change: (s: Node[]) => void;
}) {
  const [issue, error] = useState(""),
    [selected, pick] = useState(""),
    [past, undo] = useState<Node[][]>([]),
    [future, redo] = useState<Node[][]>([]);
  function apply(next: Node[]) {
    const duplicate = validate(next);
    if (duplicate) {
      error(duplicate);
      return;
    }
    error("");
    undo([...past.slice(-15), steps]);
    redo([]);
    change(next);
  }
  const nodes = steps.map((s, i) => ({
    id: s.key,
    position: s.position || { x: (i % 3) * 225, y: Math.floor(i / 3) * 120 },
    data: { label: s.key + " · " + s.operation.kind },
  }));
  const edges = steps.flatMap((s) =>
    [
      ...new Set([s.operation.source, ...(s.requires || [])].filter(Boolean)),
    ].map((source) => ({
      id: source + ">" + s.key,
      source,
      target: s.key,
      markerEnd: { type: MarkerType.ArrowClosed },
    })),
  );
  function move(changes: NodeChange[]) {
    const coords = new Map(
      changes.flatMap((c) =>
        c.type === "position" && c.position
          ? [[c.id, c.position] as const]
          : [],
      ),
    );
    if (coords.size)
      change(
        steps.map((n) =>
          coords.has(n.key) ? { ...n, position: coords.get(n.key) } : n,
        ),
      );
  }
  const item = steps.find((s) => s.key === selected);
  return (
    <>
      <div className="canvas" aria-label="Workflow canvas">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          onNodesChange={move}
          onNodeClick={(_, n) => pick(n.id)}
          deleteKeyCode={null}
          onConnect={(c) => {
            if (!c.source || !c.target) return;
            apply(
              steps.map((s) =>
                s.key === c.target
                  ? {
                      ...s,
                      requires: [...new Set([...(s.requires || []), c.source])],
                    }
                  : s,
              ),
            );
          }}
          fitView
        >
          <Background />
          <MiniMap pannable zoomable />
          <Controls />
        </ReactFlow>
      </div>
      <div className="row">
        <button
          disabled={!past.length}
          onClick={() => {
            redo([...future, steps]);
            change(past[past.length - 1]);
            undo(past.slice(0, -1));
          }}
        >
          Undo connection
        </button>
        <button
          disabled={!future.length}
          onClick={() => {
            undo([...past, steps]);
            change(future[future.length - 1]);
            redo(future.slice(0, -1));
          }}
        >
          Redo connection
        </button>
      </div>
      {item && (
        <section key={selected}>
          <h3>Configure {selected}</h3>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              try {
                const v = JSON.parse(
                  String(new FormData(e.currentTarget).get("config")),
                );
                if (
                  !v ||
                  typeof v !== "object" ||
                  v.kind !== item.operation.kind
                )
                  throw Error("Keep the selected step type.");
                apply(
                  steps.map((s) =>
                    s.key === selected ? { ...s, operation: v } : s,
                  ),
                );
              } catch (e) {
                error((e as Error).message);
              }
            }}
          >
            <label className="field">
              Step configuration
              <textarea
                name="config"
                rows={5}
                defaultValue={JSON.stringify(item.operation, null, 2)}
              />
            </label>
            {(item.requires || []).map((k) => (
              <button
                type="button"
                key={k}
                onClick={() =>
                  apply(
                    steps.map((s) =>
                      s.key === selected
                        ? { ...s, requires: s.requires?.filter((p) => p !== k) }
                        : s,
                    ),
                  )
                }
              >
                Remove prerequisite {k}
              </button>
            ))}
            <button>Update step</button>
          </form>
        </section>
      )}
      <ErrorText error={issue} />
    </>
  );
}
