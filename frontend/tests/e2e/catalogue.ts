import { expect, type Page } from "@playwright/test";
export async function catalogue(
  page: Page,
  count: number,
  width: "single" | "wide" | "standard" = "standard",
  role = "editor",
  release = false,
) {
  const rows = Array.from({ length: count }, (_, i) => ({
    id: "r" + i,
    data: {
      product_id: String(123 + i).padStart(5, "0"),
      product: i ? "Cable " + i : "Mouse",
      price: i === 1 ? null : 500,
    },
  }));
  const names =
    width === "single"
      ? ["product_id"]
      : [
          "product_id",
          "product",
          "price",
          ...(width === "wide"
            ? Array.from({ length: 17 }, (_, i) => "Supplier attribute " + i)
            : []),
        ];
  await page.addInitScript(() => {
    document.cookie = "__Host-dataforge-csrf=test; secure; path=/";
  });
  await page.route("**/api/v1/**", async (route) => {
    const url = new URL(route.request().url()),
      p = url.pathname.split("/api/v1")[1];
    let data: unknown = [];
    if (p === "/auth/refresh") data = { access_token: "fixture" };
    else if (p === "/auth/me")
      data = { id: role, email: role + "@example.test", username: role };
    else if (p === "/users/me/preferences")
      data = { theme: release ? "dark" : "light" };
    else if (p === "/workspaces")
      data = [
        { id: "supplier", name: "Supplier operations" },
        { id: "sales", name: "Sales" },
      ];
    else if (p.endsWith("/permissions"))
      data = [
        "dataset:read",
        ...(role === "viewer" ? [] : ["dataset:update"]),
        ...(role === "admin" ? ["dataset:publish"] : []),
      ];
    else if (p.endsWith("/datasets/catalogue"))
      data = {
        id: "catalogue",
        name: release
          ? "Supplier catalogue — " +
            "International-wholesale-prices-".repeat(5)
          : "Supplier catalogue",
      };
    else if (p.endsWith("/statistics"))
      data = { records: count, columns: names.length };
    else if (p.endsWith("/columns"))
      data = names.map((name) => ({
        id: name,
        name,
        kind: name === "price" ? "integer" : "text",
      }));
    else if (release && p.endsWith("/reviews"))
      data = [{ id: "review1", requested_by: "editor", status: "pending" }];
    else if (release && p.endsWith("/reviews/review1"))
      data = {
        id: "review1",
        requested_by: "editor",
        status: "pending",
        columns: { price: "integer" },
        records: [{ id: "r0", data: { ...rows[0].data, price: 550 } }],
      };
    else if (release && p.endsWith("/versions/1"))
      data = {
        id: "v1",
        version: 1,
        columns: { price: "integer" },
        records: [rows[0]],
      };
    else if (release && p.endsWith("/pipelines/runs/run1"))
      data = {
        definition: {
          name: "Supplier validation",
          steps: [
            {
              key: "price",
              operation: { kind: "validate", source: "catalogue" },
            },
          ],
        },
        status: "failed",
        attempt: 1,
        pipeline_id: "pipeline1",
        job_id: "job1",
        attention_step: "price",
        affected_dataset_id: "catalogue",
        error: "Price validation failed",
        outputs: {},
      };
    else if (p.endsWith("/state")) data = { state: "draft", latest_version: 1 };
    else if (p.endsWith("/records")) {
      const offset = Number(url.searchParams.get("offset")),
        limit = Number(url.searchParams.get("limit"));
      data = rows
        .filter((r) =>
          JSON.stringify(r.data).includes(url.searchParams.get("q") || ""),
        )
        .slice(offset, offset + limit);
    } else if (route.request().method() === "PATCH") {
      const row = rows.find((r) => p.endsWith("/" + r.id));
      Object.assign(row!.data, route.request().postDataJSON().data);
      data = row;
    }
    await route.fulfill({ json: data });
  });
  await page.goto("/w/supplier/datasets/catalogue");
  await expect(
    page.getByRole("heading", { name: /^Supplier catalogue/ }),
  ).toBeVisible();
}
