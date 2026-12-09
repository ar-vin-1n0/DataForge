import { resolve } from "node:path";

import { test, expect, type Page } from "@playwright/test";

test.use({ actionTimeout: 10000 });

import { catalogue } from "./catalogue";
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

test("loading, repeated submission and recovery preserve the typed price", async ({
  page,
}) => {
  await catalogue(page, 1);
  let release!: () => void;
  const loaded = new Promise<void>((resolve) => (release = resolve));
  await page.route("**/catalogue/columns", async (route) => {
    await loaded;
    await route.fallback();
  });
  await page.reload();
  await expect(page.getByText("Loading…").first()).toBeVisible();
  release();
  await btn(page, "Edit").click();
  const price = page.getByLabel("price", { exact: true });
  await price.fill("525");
  let finish!: () => void,
    writes = 0;
  const pending = new Promise<void>((resolve) => (finish = resolve));
  await page.route("**/records/r0", async (route) => {
    writes++;
    if (writes === 1) {
      await pending;
      await route.fulfill({ status: 503, json: { detail: "Try again" } });
    } else await route.fallback();
  });
  const save = btn(page, "Save record");
  await save.click();
  await expect(save).toBeDisabled();
  await save.evaluate((button) => button.closest("form")!.requestSubmit());
  finish();
  await expect(page.getByText("Try again")).toBeVisible();
  expect(writes).toBe(1);
  await expect(price).toHaveValue("525");
  await save.click();
  await expect(
    page.getByRole("cell", { name: "525", exact: true }),
  ).toBeVisible();
  expect(writes).toBe(2);
});
