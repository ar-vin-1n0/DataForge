import { it, expect } from "vitest";
import { validate } from "../../src/features/pipelines/pipelineValidation";
const n = (key: string, source?: string) => ({ key, operation: { source } });
it("accepts branched dependencies in any order", () =>
  expect(validate([n("c", "a"), n("a"), n("b", "a")])).toBeNull());
it("rejects missing dependencies and cycles including an extra prerequisite", () => {
  expect(validate([n("a", "x")])).toMatch(/missing/);
  expect(validate([{ ...n("a"), requires: ["b"] }, n("b", "a")])).toMatch(
    /cycle/,
  );
});
