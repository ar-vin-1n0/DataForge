import type { Node } from "./pipelines.types";
export function simpleSteps(id: string, op: string): Node[] {
  const nodes: Node[] = [
    { key: "input", operation: { kind: "dataset", dataset_id: id } },
  ];
  if (op.includes("clean"))
    nodes.push({
      key: "clean",
      operation: {
        kind: "transform",
        source: "input",
        pipeline: { name: "Cleaned dataset", steps: [{ op: "deduplicate" }] },
      },
    });
  nodes.push({
    key: "quality",
    operation: { kind: "validate", source: nodes[nodes.length - 1].key },
  });
  if (op.includes("review"))
    nodes.push({
      key: "review",
      operation: { kind: "review", source: "quality" },
    });
  return nodes;
}
