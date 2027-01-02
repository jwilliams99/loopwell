import { readFile } from "node:fs/promises";
import { execFileSync } from "node:child_process";
import assert from "node:assert/strict";
function ui(page) {
  const button = (name) => page.getByRole("button", { name, exact: true });
  return {
    button,
    click: (name) => button(name).click(),
    field: (name) => page.getByLabel(name, { exact: true }),
    text: (name) => page.getByText(name, { exact: true }).first().waitFor(),
  };
}
async function screenshot(page, tag) {
  assert.equal(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
    true,
  );
  if (process.argv[3])
    await page.screenshot({
      path:
        process.argv[3] + "/" + tag + "-" + page.viewportSize().width + ".png",
      fullPage: true,
    });
}
async function states(page) {
  const { click, text } = ui(page);
  for (const [state, label] of [
    ["live", "Recorder restarted"],
    ["missing", "No activity feed"],
    ["invalid", "Invalid activity feed"],
    ["stale", "Data delayed"],
    ["failed", "Recording failed"],
    ["offline", "Connection lost"],
  ]) {
    await page.route("**/api/v1/trends", (route) =>
      state === "offline"
        ? route.abort()
        : route.fulfill({
            json: {
              state,
              ...(["live", "stale", "failed"].includes(state)
                ? {
                    started: 1,
                    updated: 2,
                    recording: state === "live",
                    requests: 7,
                    bytes: 70,
                    rows: [[0, 7, 0, 0, 0, 70]],
                  }
                : {}),
            },
          }),
    );
    await click("Refresh");
    await text(label);
    await page.unroute("**/api/v1/trends");
  }
  await click("Refresh");
  await text("Recorder restarted");
  await click("Refresh");
  await text("Recording healthy");
}
async function join(page, name, code, otp) {
  const { field, click } = ui(page);
  await click("Set up or join");
  await field("Setup or invitation code").fill(code);
  await field("Operator name").fill(name);
  await field("Password").fill(crypto.randomUUID());
  await click("Continue");
  await field("Authenticator code").fill(
    otp(await page.getByTestId("seed").innerText()),
  );
  await click("Verify code");
  await page.getByRole("checkbox").check();
  await click("Open console");
}
async function colleague(page, role, create, otp) {
  const name = "operator-" + role;
  const { field, click } = ui(page);
  await field("Invitation name").fill(name);
  await page
    .getByRole("combobox", { name: "Invitation role" })
    .selectOption(role);
  await click("Create invitation");
  const code = await page.getByTestId("invite").innerText();
  await click("Dismiss code");
  const other = await create();
  const view = ui(other);
  await join(other, name, code, otp);
  await view.text("Recording healthy");
  assert.equal(await view.button("Businesses").count(), 0);
  assert.equal(await view.button("Access").count(), 0);
  assert.equal(await view.button("Audit").count(), 0);
  assert.equal(await view.button("15 min").count(), Number(role === "analyst"));
  await view.text("76");
  if (role === "viewer") await view.click("My account");
  await click("Refresh list");
  await click("Manage " + name);
  assert.ok(await ui(page).button("Change role").isDisabled());
  if (role === "viewer") {
    await page
      .getByRole("combobox", { name: "New role" })
      .selectOption("analyst");
    page.once("dialog", (d) => d.accept());
    await click("Change role");
  } else {
    page.once("dialog", (d) => d.accept());
    await click("Disable account");
  }
  await other.getByText(/session has ended/).waitFor();
  await other.close();
  await page.getByRole("button", { name: "Create invitation" }).waitFor();
}
async function businesses(page) {
  const { button, click, text } = ui(page);
  const field = (name) => page.getByRole("combobox", { name, exact: true });
  await button("Businesses").press("Enter");
  async function tabTo(control) {
    await page.keyboard.press("Tab");
    assert.ok(await control.evaluate((el) => document.activeElement === el));
  }
  await field("Industry").waitFor();
  for (const [label, value] of [
    ["Industry", "wholesale"],
    ["Company size", "small"],
    ["Complexity", "busy"],
  ]) {
    await tabTo(field(label));
    await field(label).selectOption(value);
  }
  await tabTo(button("Preview business"));
  await screenshot(page, "business-choices");
  await page.route(
    "**/api/v1/business_preview",
    (route) => route.fulfill({ status: 503, body: "{}" }),
    { times: 1 },
  );
  await page.keyboard.press("Enter");
  await page.getByRole("alert").waitFor();
  const download = page.getByRole("link", { name: "Download definition" });
  assert.equal(await download.count(), 0);
  await button("Try again").press("Enter");
  await download.waitFor();
  assert.equal(await page.evaluate(() => document.activeElement.tagName), "H2");
  assert.equal(
    await page
      .getByText(/\.internal$/)
      .evaluate((el) => getComputedStyle(el).color),
    await page
      .locator(".workload")
      .evaluate((el) => getComputedStyle(el).color),
  );
  await screenshot(page, "business-preview");
  const pending = page.waitForEvent("download");
  await tabTo(download);
  await page.keyboard.press("Enter");
  const file = await pending;
  assert.equal(file.suggestedFilename(), "business.json");
  const data = JSON.parse(await readFile(await file.path(), "utf8"));
  assert.deepEqual(data, {
    version: 1,
    industry: "wholesale",
    size: "small",
    complexity: "busy",
    seed: data.seed,
  });
  const replay = JSON.parse(
    execFileSync(
      "python3",
      ["-B", "-m", "artexpit.generate", "preview", await file.path()],
      { cwd: ".." },
    ),
  );
  await text(replay.company);
  await text(replay.employees[0].name);
  await text(replay.customer.name);
  await text(replay.order.goods);
  await text("72 orders");
  if (process.argv[3])
    await file.saveAs(
      process.argv[3] + "/business-" + page.viewportSize().width + ".json",
    );
  await file.delete();
  await click("Edit choices");
  assert.equal(await field("Company size").inputValue(), "small");
  await page.locator("h2:focus").waitFor();
  assert.equal(await download.count(), 0);
  const request = page.waitForRequest((req) =>
    req.url().endsWith("/business_preview"),
  );
  await click("Randomise all");
  assert.deepEqual((await request).postDataJSON(), { config: {} });
  await download.waitFor();
}
export async function monitor(page, create, otp) {
  const { click, text, field } = ui(page);
  await text("Recording healthy");
  await text("76");
  await screenshot(page, "overview");
  await click("15 min");
  await text("30");
  await click("60 min");
  await states(page);
  await businesses(page);
  await click("Access");
  await page.getByRole("button", { name: "Manage owner" }).waitFor();
  await screenshot(page, "access");
  for (const role of ["viewer", "analyst"])
    await colleague(page, role, create, otp);
  await click("Audit");
  await text("Account disablement");
  const tail = page.locator(".history").last();
  await tail.scrollIntoViewIfNeeded();
  assert.ok((await tail.innerText()).includes("Initial setup"));
  await screenshot(page, "audit");
  await click("My account");
  await click("Replace authenticator");
  await click("Cancel replacement");
  await page.clock.install();
  let guardCalls = 0;
  await page.route("**/api/v1/current", (route) => {
    guardCalls++;
    return route.fallback();
  });
  await page.route(
    "**/api/v1/confirm",
    async (route) => {
      await page.clock.fastForward(10500);
      await route.fallback();
    },
    { times: 1 },
  );
  await click("Replace authenticator");
  await field("Authenticator code").fill(
    otp(await page.getByTestId("seed").innerText()),
  );
  await click("Verify code");
  await page.getByRole("checkbox").check();
  assert.equal(guardCalls, 0);
  await page.unroute("**/api/v1/current");
  await click("Open console");
  await text("Recording healthy");
}
