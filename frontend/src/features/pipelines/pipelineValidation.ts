import type { Node } from "./pipelines.types";
export function validate(nodes: Node[]): string | null {
  const remaining = new Map(
    nodes.map((n) => [
      n.key,
      new Set([n.operation.source, ...(n.requires || [])].filter(Boolean)),
    ]),
  );
  if (remaining.size !== nodes.length)
    return "Step identifiers must be unique.";
  for (const parents of remaining.values())
    for (const p of parents)
      if (!remaining.has(p)) return "A prerequisite is missing.";
  while (remaining.size) {
    const ready = [...remaining].filter(([, p]) => !p.size);
    if (!ready.length) return "Connections must not form a cycle.";
    for (const [k] of ready) {
      remaining.delete(k);
      for (const deps of remaining.values()) deps.delete(k);
    }
  }
  return null;
}
