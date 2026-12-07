import { beforeEach, it, expect, vi } from "vitest";
beforeEach(() => {
  vi.resetModules();
  vi.stubGlobal("document", { cookie: "__Host-dataforge-csrf=abc" });
  vi.stubGlobal("navigator", {});
});
it("serializes simultaneous refresh attempts and includes the CSRF proof", async () => {
  const fetch = vi
    .fn()
    .mockResolvedValue(new Response(JSON.stringify({ access_token: "fresh" })));
  vi.stubGlobal("fetch", fetch);
  const { refresh } = await import("../../src/api/client");
  expect(await Promise.all([refresh(), refresh()])).toEqual([true, true]);
  expect(fetch).toHaveBeenCalledTimes(1);
  expect(fetch.mock.calls[0][1].headers).toEqual({ "X-CSRF-Token": "abc" });
});
it("does not retry a validation error or send a stale bearer to login", async () => {
  const fetch = vi
    .fn()
    .mockResolvedValue(
      new Response(
        JSON.stringify({
          detail: [{ loc: ["body", "email"], msg: "Invalid address" }],
        }),
        { status: 422 },
      ),
    );
  vi.stubGlobal("fetch", fetch);
  const { api, setAccess } = await import("../../src/api/client");
  setAccess("old");
  await expect(api("/auth/login", "POST", {}, false)).rejects.toThrow(
    "email Invalid address",
  );
  expect(fetch).toHaveBeenCalledTimes(1);
  expect(fetch.mock.calls[0][1].headers.Authorization).toBeUndefined();
});
