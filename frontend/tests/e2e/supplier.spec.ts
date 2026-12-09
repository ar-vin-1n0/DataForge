import { resolve } from "node:path";

import { test, expect, type Page } from "@playwright/test";

test.use({ actionTimeout: 10000 });

async function catalogue(
  page: Page,
  count: number,
  width: "single" | "wide" | "standard" = "standard",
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
for (const destination of ["Quality", "Datasets", "workspace", "Back"])
  test(
    "keep unsaved edit when navigating to " + destination,
    async ({ page }) => {
      await catalogue(page, 25);
      // Give Back a committed history entry inside the application.
      await btn(page, "Columns").click();
      await expect(
        page.getByRole("heading", { name: "Dataset schema" }),
      ).toBeVisible();
      await btn(page, "Records").click();
      await expect(page).toHaveURL(/tab=Records/);
      await btn(page, "Edit").first().click();
      const price = page.getByLabel("price", { exact: true });
      await price.fill("550");
      if (destination === "Quality") await btn(page, "Quality").click();
      if (destination === "Datasets")
        await page
          .getByRole("navigation")
          .getByRole("link", { name: "Datasets", exact: true })
          .click();
      if (destination === "workspace")
        await page.getByLabel("Active workspace").selectOption("sales");
      if (destination === "Back") await page.evaluate(() => history.back());
      await expect(page.getByRole("dialog")).toBeVisible();
      await btn(page, "Keep editing").click();
      await expect(price).toHaveValue("550");
      await expect(page).toHaveURL(/tab=Records/);
    },
  );
test("reverted edits leave silently and discard completes navigation", async ({
  page,
}) => {
  await catalogue(page, 25);
  await btn(page, "Edit").first().click();
  const price = page.getByLabel("price", { exact: true });
  await price.fill("550");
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
for (const columns of ["single", "wide"] as const)
  test("390px drawer and " + columns + " catalogue", async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await catalogue(page, 25, columns);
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
    if (columns === "wide")
      expect(
        await page
          .locator(".record-grid")
          .evaluate((el) => el.scrollWidth > el.clientWidth),
      ).toBe(true);
    await btn(page, "Edit").first().click();
    await expect(
      page.getByLabel("product_id", { exact: true }),
    ).toBeInViewport();
  });

for (const width of [390, 1440])
  test("five supplier prototype screens at " + width, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.route("**/__supplier-prototype", (route) =>
      route.fulfill({
        path: resolve("../docs/prototypes/supplier.html"),
        contentType: "text/html; charset=utf-8",
      }),
    );
    await page.goto("/__supplier-prototype");
    for (const name of [
      "Dataset library",
      "Data",
      "Quality",
      "Publication review",
      "Run detail",
    ]) {
      await btn(page, name).click();
      await expect(
        page.getByRole("heading", { name, exact: true }),
      ).toBeVisible();
      expect(
        await page.evaluate(() => document.documentElement.scrollWidth),
      ).toBe(width);
    }
    await btn(page, "Data").click();
    await btn(page, "Edit mouse").click();
    await page.getByLabel("Mouse price").fill("550");
    await btn(page, "Save draft").click();
    await btn(page, "Submit for approval").click();
    await expect(page.getByText("₹500 → ₹550")).toBeVisible();
    await expect(btn(page, "Approve and publish")).toBeDisabled();
    await page.getByLabel("Test role").selectOption("Admin");
    await btn(page, "Approve and publish").click();
    await btn(page, "Data").click();
    await expect(page.getByText(/Published price ₹550/)).toBeVisible();
    await page.getByLabel("Test role").selectOption("Viewer");
    await expect(btn(page, "Edit mouse")).toBeDisabled();
    await page.getByLabel("Empty workspace").check();
    await expect(
      page.getByText("No datasets in this workspace."),
    ).toBeVisible();
  });

test("conflicting save retains the edited value and retries against the inspected revision", async ({
  page,
}) => {
  await catalogue(page, 25);
  await btn(page, "Edit").first().click();
  let writes = 0;
  await page.route("**/records/r0", async (route) => {
    const latest = {
      id: "r0",
      data: { product_id: "00123", product: "New mouse", price: 525 },
    };
    if (route.request().method() === "GET")
      return route.fulfill({ json: latest });
    writes++;
    if (writes === 1)
      return route.fulfill({ status: 409, json: { detail: "Record changed" } });
    expect(route.request().postDataJSON()).toEqual({
      data: { price: 550 },
      expected: latest.data,
    });
    return route.fulfill({ json: latest });
  });
  await page.getByLabel("price", { exact: true }).fill("550");
  await btn(page, "Save record").click();
  await expect(page.getByText("Latest saved values")).toBeVisible();
  await expect(page.getByLabel("price", { exact: true })).toHaveValue("550");
  await btn(page, "Save record").click();
  await expect(page.getByRole("region", { name: "Record editor" })).toHaveCount(
    0,
  );
  expect(writes).toBe(2);
});
