import { createElement as h } from "react";
import { renderToStaticMarkup as render } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { Pager, Field, Busy, Empty, ErrorText } from "../../src/components/ui";
describe("release controls", () => {
  it.each([
    [0, false, true, true],
    [0, true, true, false],
    [1, false, false, true],
  ] as const)(
    "page %s with more=%s",
    (page, more, previousDisabled, nextDisabled) => {
      const html = render(h(Pager, { page, more, set: () => {} }));
      expect(html.includes('<button disabled="">Previous')).toBe(
        previousDisabled,
      );
      expect(html.includes('<button disabled="">Next')).toBe(nextDisabled);
      expect(html).toContain("Page " + (page + 1));
    },
  );
  it("keeps the accessible field label and input type together", () => {
    const html = render(
      h(Field, {
        label: "Price",
        children: h("input", { type: "number", step: ".01" }),
      }),
    );
    const id = html.match(/for="([^"]+)"/)?.[1];
    expect(id).toBeTruthy();
    expect(html).toContain('id="' + id + '"');
    expect(html).toContain('type="number"');
  });
  it("distinguishes loading, empty and error feedback", () => {
    expect(render(h(Busy))).toContain('role="status"');
    expect(render(h(Empty, { children: "No records yet" }))).toContain(
      "No records yet",
    );
    expect(render(h(ErrorText, { error: new Error("Save failed") }))).toMatch(
      /role="alert".*Save failed/,
    );
    expect(render(h(ErrorText, { error: null }))).toBe("");
  });
});
