import { chromium, expect, test } from "@playwright/test";
import { resolve } from "node:path";
import { catalogue } from "./catalogue";
for (const width of [390, 768, 1440])
  test("release layouts at " + width, async ({ baseURL }, info) => {
    const ext = resolve("tests/zoom-extension");
    const context = await chromium.launchPersistentContext("", {
      channel: "chromium",
      executablePath: process.env.CHROMIUM_PATH,
      viewport: { width, height: 900 },
      baseURL,
      args: ["--disable-extensions-except=" + ext, "--load-extension=" + ext],
    });
    try {
      const page = await context.newPage();
      await catalogue(page, 25, "wide", "admin", true);
      const worker =
        context.serviceWorkers()[0] ??
        (await context.waitForEvent("serviceworker"));
      for (const zoom of [1, 2]) {
        await page.goto("/w/supplier/datasets/catalogue");
        const originalRatio = await page.evaluate(() => devicePixelRatio);
        await worker.evaluate(async (factor) => {
          const api = (globalThis as any).chrome.tabs;
          const tabs = await api.query({});
          const tab = tabs.find((t: any) => t.url?.includes("/w/supplier/"));
          await api.setZoom(tab.id, factor);
        }, zoom);
        if (zoom === 2)
          await expect
            .poll(() => page.evaluate(() => devicePixelRatio))
            .toBe(originalRatio * 2);
        const capture = async (name: string) => {
          await expect
            .poll(() =>
              page.evaluate(
                () =>
                  document.documentElement.scrollWidth -
                  document.documentElement.clientWidth,
              ),
            )
            .toBe(0);
          await page.screenshot({
            path: info.outputPath(name + "-" + width + "-" + zoom + "x.png"),
          });
        };
        await expect(page.locator("html")).toHaveAttribute(
          "data-theme",
          "dark",
        );
        await expect(page.locator(".record-grid tbody tr")).toHaveCount(25);
        const contrast = await page
          .locator(".record-grid tbody td")
          .filter({ hasText: "00123" })
          .first()
          .evaluate((cell) => {
            const luminance = (rgb: string) => {
              const channels = rgb
                .match(/\d+(?:\.\d+)?/g)!
                .slice(0, 3)
                .map((v) => {
                  const n = Number(v) / 255;
                  return n <= 0.04045
                    ? n / 12.92
                    : ((n + 0.055) / 1.055) ** 2.4;
                });
              return (
                0.2126 * channels[0] +
                0.7152 * channels[1] +
                0.0722 * channels[2]
              );
            };
            let parent: Element | null = cell;
            while (
              parent &&
              getComputedStyle(parent).backgroundColor === "rgba(0, 0, 0, 0)"
            )
              parent = parent.parentElement;
            const a = luminance(getComputedStyle(cell).color),
              b = luminance(getComputedStyle(parent!).backgroundColor);
            return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
          });
        expect(contrast).toBeGreaterThanOrEqual(4.5);
        await page.keyboard.press("Tab");
        await expect(page.locator(":focus-visible")).toHaveCount(1);
        const firstFocus = await page
          .locator(":focus")
          .evaluate((el) => el.outerHTML);
        await page.keyboard.press("Tab");
        await expect(page.locator(":focus-visible")).toHaveCount(1);
        expect(
          await page.locator(":focus").evaluate((el) => el.outerHTML),
        ).not.toBe(firstFocus);
        await page.keyboard.press("Shift+Tab");
        expect(
          await page.locator(":focus").evaluate((el) => el.outerHTML),
        ).toBe(firstFocus);
        await capture("grid");
        if (
          await page.evaluate(() => matchMedia("(max-width:600px)").matches)
        ) {
          const toggle = page.getByRole("button", {
            name: "Toggle navigation",
          });
          await toggle.focus();
          await page.keyboard.press("Enter");
          await expect(
            page.getByRole("navigation").getByRole("link").first(),
          ).toBeFocused();
          await page.keyboard.press("Escape");
          await expect(toggle).toBeFocused();
        }
        const opener = page
          .getByRole("button", { name: "Edit", exact: true })
          .first();
        await opener.focus();
        await page.keyboard.press("Enter");
        await expect(
          page.getByLabel("product_id", { exact: true }),
        ).toBeFocused();
        await capture("editor");
        await page.getByRole("button", { name: "Cancel", exact: true }).focus();
        await page.keyboard.press("Enter");
        await expect(opener).toBeFocused();
        await page.getByRole("button", { name: "Review submission" }).click();
        await expect(
          page.getByRole("heading", { name: "Proposed field changes" }),
        ).toBeVisible();
        await capture("review");
        await page.goto("/w/supplier/jobs?run=run1");
        await expect(page.getByText("Price validation failed")).toBeVisible();
        await capture("run");
      }
    } finally {
      await context.close();
    }
  });
