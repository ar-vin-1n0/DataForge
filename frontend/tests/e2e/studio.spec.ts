import { randomUUID } from "node:crypto";
import { test, expect, type APIRequestContext } from "@playwright/test";
const inbox = process.env.MAILPIT_URL || "http://localhost:8025";
async function otp(request: APIRequestContext, email: string, subject: string) {
  let code = "";
  await expect
    .poll(
      async () => {
        const list = await (
          await request.get(inbox + "/api/v1/messages?limit=100")
        ).json();
        const m = list.messages.find(
          (m: any) =>
            m.Subject === subject && m.To.some((t: any) => t.Address === email),
        );
        if (m) {
          const detail = await (
            await request.get(inbox + "/api/v1/message/" + m.ID)
          ).json();
          code = detail.Text.match(/ is (\d+)\./)?.[1] || "";
        }
        return code;
      },
      { timeout: 15000 },
    )
    .toMatch(/^\d+$/);
  return code;
}
async function account(client: APIRequestContext, mail: APIRequestContext) {
  const username = "team" + randomUUID().replaceAll("-", "").slice(0, 12),
    email = username + "@example.com",
    password = "Team workflow password 42";
  const signup = await client.post("/api/v1/auth/register", {
    data: { username, email, password },
  });
  expect(signup.status()).toBe(201);
  const verified = await client.post("/api/v1/auth/verify-email/confirm", {
    data: {
      challenge_id: (await signup.json()).challenge_id,
      otp: await otp(mail, email, "DataForge code to verify your email"),
    },
  });
  expect(verified.ok()).toBe(true);
  const attempt = await client.post("/api/v1/auth/login", {
    data: { email, password },
  });
  const session = await client.post("/api/v1/auth/login/confirm", {
    data: {
      challenge_id: (await attempt.json()).challenge_id,
      otp: await otp(mail, email, "DataForge code to sign in"),
    },
  });
  expect(session.ok()).toBe(true);
  return {
    email,
    id: (await verified.json()).id,
    headers: {
      Authorization: "Bearer " + (await session.json()).access_token,
    },
  };
}
test("verified account imports, edits, cleans, publishes and schedules data", async ({
  page,
  request,
}) => {
  const name = "studio" + randomUUID().replaceAll("-", "").slice(0, 12),
    email = name + "@example.com",
    errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("dialog", (d) => d.accept());
  await page.goto("/");
  await page.getByRole("button", { name: "Create an account" }).click();
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByLabel("Username").fill(name);
  await page
    .getByLabel("Password", { exact: true })
    .fill("Studio test password 2026");
  await page
    .getByRole("button", { name: "Create account", exact: true })
    .click();
  await page
    .getByLabel("Verification code")
    .fill(await otp(request, email, "DataForge code to verify your email"));
  await page.getByRole("button", { name: "Continue" }).click();
  await page
    .getByLabel("Password", { exact: true })
    .fill("Studio test password 2026");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page
    .getByLabel("Verification code")
    .fill(await otp(request, email, "DataForge code to sign in"));
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByRole("button", { name: "Create workspace" }).click();
  await expect(
    page.getByRole("heading", { name: "Workspace overview" }),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Workspace overview" }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Import data" }).click();
  await page.getByLabel("Data file").setInputFiles({
    name: "inventory.csv",
    mimeType: "text/csv",
    buffer: Buffer.from("product,stock\nPaper,12\nPaper,12\nPens,3\n"),
  });
  await page.getByRole("button", { name: "Import dataset" }).click();
  await expect(
    page.getByRole("heading", { name: "inventory", exact: true }),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "inventory", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Edit", exact: true }).last().click();
  await page.getByLabel("stock", { exact: true }).fill("5");
  await page.getByRole("button", { name: "Save record" }).click();
  await expect(
    page.getByRole("cell", { name: "5", exact: true }),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByRole("cell", { name: "5", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Columns", exact: true }).click();
  const stock = page
    .getByRole("row")
    .filter({ has: page.getByRole("cell", { name: "stock", exact: true }) });
  await stock.getByText("Edit column", { exact: true }).click();
  await stock.getByLabel("Column name", { exact: true }).fill("quantity");
  await stock.getByRole("button", { name: "Save column" }).click();
  await expect(
    page.getByRole("cell", { name: "quantity", exact: true }),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByRole("cell", { name: "quantity", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Quality", exact: true }).click();
  await page.getByRole("button", { name: "Run validation" }).click();
  await expect(
    page.getByRole("heading", { name: "2 invalid of 3 records" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Preview duplicate removal" }).click();
  await page.getByRole("button", { name: "Preview changes" }).click();
  await expect(
    page.getByRole("heading", { name: "Preview · 2 output records" }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Create transformed dataset" })
    .click();
  await page.getByRole("link", { name: "Open transformed dataset" }).click();
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "inventory cleaned", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "History", exact: true }).click();
  await page.getByRole("button", { name: "Publish draft" }).click();
  await page
    .getByRole("button", { name: "Publish & connect", exact: true })
    .click();
  const pending = page.waitForEvent("download");
  await page.getByRole("button", { name: "CSV", exact: true }).click();
  expect((await pending).suggestedFilename()).toBe("version-1.csv");
  await page
    .getByRole("navigation")
    .getByRole("link", { name: "Pipelines" })
    .click();
  await page.getByLabel("Pipeline name").fill("Inventory quality");
  await page
    .getByLabel("Source dataset")
    .selectOption({ label: "inventory cleaned" });
  await page.getByLabel("Workflow", { exact: true }).selectOption("validate");
  await page.getByRole("button", { name: "Save pipeline" }).click();
  await expect(
    page.getByRole("button", { name: "Run pipeline" }),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByRole("button", { name: "Run pipeline" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Run pipeline" }).click();
  await page.getByRole("button", { name: "Set weekly schedule" }).click();
  await expect(page.getByText("Monday at 09:00 UTC")).toBeVisible();
  await page.reload();
  await expect(page.getByText("Monday at 09:00 UTC")).toBeVisible();
  await page
    .getByRole("navigation")
    .getByRole("link", { name: "Runs" })
    .click();
  await expect(
    page.getByRole("cell", { name: "succeeded", exact: true }),
  ).toBeVisible({ timeout: 30000 });
  await page.getByRole("button", { name: "Logs", exact: true }).first().click();
  await expect(
    page.getByRole("cell", { name: "Completed", exact: true }),
  ).toBeVisible();
  await page.getByText("Administration", { exact: true }).click();
  await page
    .getByRole("navigation")
    .getByRole("link", { name: "Settings" })
    .click();
  await page.getByLabel("Theme", { exact: true }).selectOption("dark");
  await page.getByRole("button", { name: "Save preferences" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.reload();
  await expect(page.getByLabel("Theme", { exact: true })).toBeVisible();
  await page.getByLabel("Account menu").click();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(
    page.getByRole("heading", { name: "Welcome back" }),
  ).toBeVisible();
  expect(errors).toEqual([]);
});
test("a mobile business user recovers access, switches workspaces and imports a template", async ({
  page,
  request,
}) => {
  const username = "business" + randomUUID().replaceAll("-", "").slice(0, 12),
    email = username + "@example.com",
    password = "Business recovery password 42";
  const signup = await request.post("/api/v1/auth/register", {
    data: { username, email, password: "Initial account password 28" },
  });
  expect(signup.status()).toBe(201);
  expect(
    (
      await request.post("/api/v1/auth/verify-email/confirm", {
        data: {
          challenge_id: (await signup.json()).challenge_id,
          otp: await otp(request, email, "DataForge code to verify your email"),
        },
      })
    ).status(),
  ).toBe(200);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/");
  await page.getByRole("button", { name: "Forgot password?" }).click();
  await page.getByLabel("Email", { exact: true }).fill(email);
  await page.getByRole("button", { name: "Continue" }).click();
  await page
    .getByLabel("Verification code")
    .fill(await otp(request, email, "DataForge code to reset your password"));
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(
    page.getByRole("heading", { name: "Welcome back" }),
  ).toBeVisible();
  await page.getByLabel("Password", { exact: true }).fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page
    .getByLabel("Verification code")
    .fill(await otp(request, email, "DataForge code to sign in"));
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByRole("button", { name: "Business", exact: true }).click();
  await page.getByLabel("Organization name").fill("Sample company");
  await page.getByLabel("Workspace name").fill("Operations");
  await page
    .getByRole("button", { name: "Create workspace", exact: true })
    .click();
  await page.getByRole("button", { name: "Toggle navigation" }).click();
  await page
    .getByRole("navigation")
    .getByRole("link", { name: "Datasets" })
    .click();
  await page
    .getByRole("button", { name: "Create dataset", exact: true })
    .click();
  await page.getByRole("link", { name: "Templates" }).click();
  await page.getByLabel("Category").selectOption("Finance");
  await page.getByRole("button", { name: "Use template" }).click();
  await expect(
    page.getByRole("heading", { name: "Expense ledger" }),
  ).toBeVisible();
  await page.getByText("Organize dataset", { exact: true }).click();
  await page
    .getByLabel("Dataset name", { exact: true })
    .fill("Travel expenses");
  await page.getByRole("button", { name: "Rename dataset" }).click();
  await expect(
    page.getByRole("heading", { name: "Travel expenses" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Add to favorites" }).click();
  await page.getByRole("button", { name: "Toggle navigation" }).click();
  await page
    .getByRole("navigation")
    .getByRole("link", { name: "Datasets" })
    .click();
  await page.getByRole("button", { name: "Favorites", exact: true }).click();
  await expect(
    page.getByRole("cell", { name: "Travel expenses" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Toggle navigation" }).click();
  await page.getByText("Administration", { exact: true }).click();
  await page
    .getByRole("navigation")
    .getByRole("link", { name: "Team" })
    .click();
  await page
    .locator("summary")
    .filter({ hasText: /^Create workspace$/ })
    .click();
  await page
    .getByLabel("Workspace name", { exact: true })
    .last()
    .fill("Research");
  await page.getByLabel("URL slug", { exact: true }).fill("research");
  await page
    .getByRole("button", { name: "Create workspace", exact: true })
    .click();
  await page.getByLabel("Active workspace").selectOption({ label: "Research" });
  await expect(
    page.getByRole("heading", { name: "Workspace overview" }),
  ).toBeVisible();
  await expect(
    page.getByText("Imported datasets will appear here."),
  ).toBeVisible();
  expect(
    await page.locator("body").evaluate((e) => e.scrollWidth <= innerWidth),
  ).toBe(true);
});

test("an invited viewer can read the shared workspace and cannot edit it", async ({
  page,
  request,
}) => {
  const owner = await account(request, request),
    viewer = await account(page.request, request);
  const initial = await request.post("/api/v1/users/me/onboarding", {
    headers: owner.headers,
    data: {
      mode: "business",
      organization: "Field team",
      workspace: "Shared data",
    },
  });
  const wid = (await initial.json()).workspace_id,
    workspace = "/api/v1/workspaces/" + wid;
  const org = (
    await (await request.get(workspace, { headers: owner.headers })).json()
  ).organization_id;
  expect(
    (
      await request.post("/api/v1/organizations/" + org + "/members", {
        headers: owner.headers,
        data: { user_id: viewer.id, role: "member" },
      })
    ).status(),
  ).toBe(201);
  expect(
    (
      await request.post(workspace + "/datasets", {
        headers: owner.headers,
        data: { name: "Shared ledger" },
      })
    ).status(),
  ).toBe(201);
  expect(
    (
      await request.post("/api/v1/invitations", {
        headers: owner.headers,
        data: {
          organization_id: org,
          workspace_id: wid,
          workspace_role: "viewer",
          email: viewer.email,
        },
      })
    ).status(),
  ).toBe(201);
  const mail = (
    await (await request.get(inbox + "/api/v1/messages?limit=100")).json()
  ).messages.find(
    (m: any) =>
      m.Subject === "DataForge invitation" &&
      m.To.some((t: any) => t.Address === viewer.email),
  );
  const message = await (
    await request.get(inbox + "/api/v1/message/" + mail.ID)
  ).json();
  const token = message.Text.trim().split(/\s+/).pop();
  await page.goto("/");
  await page.getByText("Join with an invitation", { exact: true }).click();
  await page.getByLabel("Invitation token").fill(token);
  await page.getByRole("button", { name: "Accept invitation" }).click();
  await expect(
    page.getByRole("heading", { name: "Workspace overview" }),
  ).toBeVisible();
  await expect(
    page.getByRole("navigation").getByRole("link", { name: "Monitoring" }),
  ).toHaveCount(0);
  await page
    .getByRole("navigation")
    .getByRole("link", { name: "Datasets" })
    .click();
  await expect(page.getByRole("button", { name: "Import data" })).toHaveCount(
    0,
  );
  await page.getByRole("link", { name: "Open dataset" }).click();
  await expect(
    page.getByRole("heading", { name: "Shared ledger" }),
  ).toBeVisible();
  await expect(page.getByRole("button", { name: "Add record" })).toHaveCount(0);
  expect(
    (
      await request.post(workspace + "/datasets", {
        headers: viewer.headers,
        data: { name: "Cannot create" },
      })
    ).status(),
  ).toBe(403);
});

test("supplier editor submits a price and a separate admin reviews its live diff", async ({
  browser,
  request,
  page,
  baseURL,
}) => {
  const owner = await account(request, request),
    editor = await account(page.request, request);
  const org = await request.post("/api/v1/users/me/onboarding", {
    headers: owner.headers,
    data: {
      mode: "business",
      organization: "Supplier team",
      workspace: "Price updates",
    },
  });
  const wid = (await org.json()).workspace_id,
    root = "/api/v1/workspaces/" + wid;
  const orgId = (
    await (await request.get(root, { headers: owner.headers })).json()
  ).organization_id;
  for (const [url, role] of [
    ["/api/v1/organizations/" + orgId + "/members", "member"],
    [root + "/members", "editor"],
  ]) {
    expect(
      (
        await request.post(url, {
          headers: owner.headers,
          data: { user_id: editor.id, role },
        })
      ).status(),
    ).toBe(201);
  }
  const uploaded = await request.post(root + "/datasets/uploads", {
    headers: owner.headers,
    multipart: {
      name: "Supplier catalogue",
      file: {
        name: "supplier.csv",
        mimeType: "text/csv",
        buffer: Buffer.from("product_id,product,price\n00123,Mouse,500\n"),
      },
    },
  });
  const id = (await uploaded.json()).dataset_id,
    ds = root + "/datasets/" + id,
    url = "/w/" + wid + "/datasets/" + id;
  expect(
    (await request.post(ds + "/versions", { headers: owner.headers })).status(),
  ).toBe(201);
  page.on("dialog", (dialog) => dialog.accept());
  await page.goto(url);
  await page.getByRole("button", { name: "Edit", exact: true }).click();
  await page.getByLabel("price", { exact: true }).fill("550");
  await page.getByRole("button", { name: "Save record" }).click();
  await expect(
    page.getByRole("cell", { name: "550", exact: true }),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByRole("cell", { name: "550", exact: true }),
  ).toBeVisible();
  await page
    .getByRole("button", { name: "Submit for review", exact: true })
    .click();
  await expect(page.getByText(/Review pending/)).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Review submission" }),
  ).toHaveCount(0);
  const admin = await browser.newContext({
    baseURL,
    storageState: await request.storageState(),
  });
  try {
    const manager = await admin.newPage();
    await manager.goto(url);
    await expect(
      manager.getByRole("button", { name: "Publish draft" }),
    ).toHaveCount(0);
    await manager.getByRole("button", { name: "Review submission" }).click();
    const change = manager.getByRole("row").filter({
      has: manager.getByRole("cell", { name: "price", exact: true }),
    });
    for (const value of ["00123", "500", "550"])
      await expect(
        change.getByRole("cell", { name: value, exact: true }),
      ).toBeVisible();
    await manager.getByRole("button", { name: "Submit decision" }).click();
    await expect(
      manager.getByText(
        /Live version 2 · Draft matches live · Review approved/,
      ),
    ).toBeVisible();
    await manager.reload();
    await expect(
      manager.getByText(/Live version 2 · Draft matches live/),
    ).toBeVisible();
    await page.getByRole("button", { name: "History", exact: true }).click();
    await page
      .getByRole("row")
      .filter({ has: page.getByRole("cell", { name: "1", exact: true }) })
      .getByRole("button", { name: "Restore to draft" })
      .click();
    await expect(page.getByText(/Draft restored/)).toBeVisible();
    await page.reload();
    await expect(
      page.getByText(/Live version 2 · Draft changes/),
    ).toBeVisible();
    await page
      .getByRole("button", { name: "Submit for review", exact: true })
      .click();
    await expect(page.getByText(/Review pending/)).toBeVisible();
    await page.reload();
    await expect(
      page.getByRole("button", { name: /Awaiting review/ }),
    ).toBeVisible();
    await manager.goto(url);
    await manager.getByRole("button", { name: "Review submission" }).click();
    await manager.getByRole("button", { name: "Submit decision" }).click();
    await expect(
      manager.getByText(/Live version 3 · Draft matches live/),
    ).toBeVisible();
    await manager.reload();
    await expect(
      manager.getByText(/Live version 3 · Draft matches live/),
    ).toBeVisible();
    const version = await request.get(ds + "/versions/3", {
      headers: owner.headers,
    });
    expect((await version.json()).records[0].data.price).toBe(500);
    const rule = await request.post(ds + "/validation/rules", {
      headers: owner.headers,
      data: { kind: "min", column: "price", value: 600 },
    });
    expect(rule.ok()).toBeTruthy();
    const pipeline = await request.post(root + "/pipelines", {
      headers: owner.headers,
      data: {
        name: "Supplier price gate",
        steps: [
          { key: "input", operation: { kind: "dataset", dataset_id: id } },
          {
            key: "check",
            operation: {
              kind: "validate",
              source: "input",
              stop_on_invalid: true,
            },
          },
        ],
      },
    });
    expect(pipeline.ok()).toBeTruthy();
    const run = await request.post(
      root + "/pipelines/" + (await pipeline.json()).id + "/runs",
      { headers: owner.headers },
    );
    expect(run.status()).toBe(202);
    await manager.goto("/w/" + wid + "/jobs?run=" + (await run.json()).id);
    await expect(
      manager.getByText(/Step requiring attention: check/),
    ).toBeVisible({ timeout: 30000 });
    await manager.reload();
    await expect(
      manager.getByRole("link", { name: "Inspect affected dataset" }),
    ).toHaveAttribute("href", new RegExp(id));
    // Simulate a supplier feed being retired between design and execution.
    const headers = owner.headers;
    const feed = await request.post(root + "/datasets", {
      headers,
      data: { name: "Temporary supplier feed" },
    });
    expect(feed.status()).toBe(201);
    const feedId = (await feed.json()).id;
    const retired = await request.post(root + "/pipelines", {
      headers,
      data: {
        name: "Retired feed check",
        steps: [
          { key: "source", operation: { kind: "dataset", dataset_id: feedId } },
        ],
      },
    });
    expect(retired.status()).toBe(201);
    expect(
      (
        await request.delete(root + "/datasets/" + feedId, { headers })
      ).status(),
    ).toBe(204);
    const failed = await request.post(
      root + "/pipelines/" + (await retired.json()).id + "/runs",
      { headers },
    );
    expect(failed.status()).toBe(202);
    await manager.goto("/w/" + wid + "/jobs?run=" + (await failed.json()).id);
    await expect(
      manager.getByRole("alert").filter({ hasText: "Failed (404)" }),
    ).toBeVisible({ timeout: 30000 });
    await manager.reload();
    await expect(
      manager.getByText(/Step requiring attention: source/),
    ).toBeVisible();
    await expect(
      manager.getByRole("button", { name: "Run pipeline again" }),
    ).toBeVisible();
  } finally {
    await admin.close();
  }
});
