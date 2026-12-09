import { test, expect, type Page } from "@playwright/test";

async function catalogue(
  page: Page,
  count: number,
  wide = false,
  role = "editor",
) {
  const rows = Array.from({ length: count }, (_, i) => ({
    id: "r" + i,
    data: {
      product_id: String(123 + i).padStart(5, "0"),
      product: i ? "Cable " + i : "Mouse",
      price: i === 1 ? null : 500,
    },
  }));
  const names = [
    "product_id",
    "product",
    "price",
    ...(wide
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
    else if (p === "/users/me/preferences") data = { theme: "light" };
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
      data = { id: "catalogue", name: "Supplier catalogue" };
    else if (p.endsWith("/statistics"))
      data = { records: count, columns: names.length };
    else if (p.endsWith("/columns"))
      data = names.map((name) => ({
        id: name,
        name,
        kind: name === "price" ? "integer" : "text",
      }));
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
    page.getByRole("heading", { name: "Supplier catalogue" }),
  ).toBeVisible();
}
const btn = (page: Page, name: string) =>
  page.getByRole("button", { name, exact: true });
for (const n of [0, 24, 25, 26, 50])
  test("supplier pagination " + n, async ({ page }) => {
    await catalogue(page, n);
    const panel = page.locator(".record-grid");
    const next = page
      .locator(".record-grid ~ .pager")
      .getByRole("button", { name: "Next" });
    await expect(panel.locator("tbody tr")).toHaveCount(Math.min(n, 25));
    if (n > 25) {
      await next.click();
      await expect(panel.locator("tbody tr")).toHaveCount(n - 25);
    }
    await expect(next).toBeDisabled();
    if (!n) await expect(page.getByText("No records yet")).toBeVisible();
    await page.getByLabel("Search records").fill("nonexistent");
    await expect(btn(page, "Clear search")).toBeVisible();
  });
test("row sheet focuses and restores the first and last edit button", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await catalogue(page, 25);
  for (const index of [0, 24]) {
    const edit = btn(page, "Edit").nth(index);
    await edit.click();
    const first = page
      .getByRole("region", { name: "Record editor" })
      .getByLabel("product_id");
    await expect(first).toBeFocused();
    await expect(first).toBeInViewport();
    if (index === 24) {
      await page.getByLabel("price", { exact: true }).fill("550");
      await btn(page, "Save record").click();
    } else await btn(page, "Cancel").click();
    await expect(edit).toBeFocused();
  }
});
test("dirty guard covers tabs, sidebar, workspace switch and Back", async ({
  page,
}) => {
  await catalogue(page, 25);
  await btn(page, "Columns").click();
  await btn(page, "Records").click();
  await btn(page, "Edit").first().click();
  const price = page.getByLabel("price", { exact: true });
  await price.fill("550");
  for (const navigate of [
    () => btn(page, "Quality").click(),
    () =>
      page
        .getByRole("navigation")
        .getByRole("link", { name: "Datasets" })
        .click(),
    () => page.getByLabel("Active workspace").selectOption("sales"),
    () => page.evaluate(() => history.back()),
  ]) {
    await navigate();
    await btn(page, "Keep editing").click();
    await expect(price).toHaveValue("550");
  }
  await price.fill("500");
  await btn(page, "Columns").click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await btn(page, "Records").click();
  await btn(page, "Edit").first().click();
  await price.fill("550");
  await btn(page, "Quality").click();
  await btn(page, "Discard changes").click();
  await expect(
    page.getByRole("heading", { name: "Quality checks" }),
  ).toBeVisible();
});
test("phone drawer preserves viewport and wide grid scrolls locally", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await catalogue(page, 25, true);
  const widths = () =>
    page.evaluate(() => [
      document.documentElement.scrollWidth,
      document.querySelector("main")!.clientWidth,
    ]);
  const closed = await widths();
  expect(closed[0]).toBe(390);
  await btn(page, "Toggle navigation").click();
  await expect(page.getByRole("navigation")).toBeVisible();
  expect(await widths()).toEqual(closed);
  await page.keyboard.press("Escape");
  expect(
    await page
      .locator(".record-grid")
      .evaluate((el) => el.scrollWidth > el.clientWidth),
  ).toBe(true);
  await btn(page, "Edit").first().click();
  await expect(page.getByLabel("product_id", { exact: true })).toBeInViewport();
});
