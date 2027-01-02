import { monitor } from "./monitor.mjs";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { createInterface } from "node:readline";
import { request } from "node:https";
import { createHmac, randomBytes } from "node:crypto";
import assert from "node:assert/strict";
import { chromium } from "playwright";

function otp(secret, tick = Math.floor(Date.now() / 30000)) {
  const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
  const bits = [...secret]
    .map((c) => alphabet.indexOf(c).toString(2).padStart(5, "0"))
    .join("");
  const key = Buffer.from(bits.match(/.{8}/g).map((b) => parseInt(b, 2)));
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(tick));
  const digest = createHmac("sha256", key).update(counter).digest();
  return String(
    (digest.readUInt32BE(digest.at(-1) & 15) & 0x7fffffff) % 1000000,
  ).padStart(6, "0");
}

// Pin this fixture's public certificate in the test transport. No machine trust changes.
async function forward(route, fixture) {
  const req = route.request();
  const url = new URL(req.url());
  if (url.origin !== fixture.origin) throw Error("unexpected outbound request");
  const headers = await req.allHeaders();
  if (url.pathname.startsWith("/api/")) assert.equal(headers.cookie, undefined);
  else assert.equal(headers.authorization, undefined);
  const result = await new Promise((resolve, reject) => {
    const upstream = request(
      url,
      { ca: fixture.certificate, method: req.method(), headers, agent: false },
      (res) => {
        const chunks = [];
        res.on("data", (c) => chunks.push(c));
        res.on("end", () =>
          resolve({
            status: res.statusCode,
            body: Buffer.concat(chunks),
            headers: res.headers,
          }),
        );
      },
    );
    upstream.on("error", reject);
    upstream.end(req.postDataBuffer());
  });
  await route.fulfill(result);
}

async function checkSettings(page) {
  const port = page.getByLabel("Simulator port");
  const review = page.getByRole("button", { name: "Check settings" });
  await port.fill(await page.getByLabel("Console port").inputValue());
  await review.click();
  await page.getByRole("alert").waitFor();
  await port.fill("18020");
  await review.click();
  const download = page.waitForEvent("download");
  await page.getByRole("link", { name: "Download configuration" }).click();
  const file = await download;
  const data = JSON.parse(
    await (
      await file.createReadStream()
    )
      .toArray()
      .then((parts) => Buffer.concat(parts).toString()),
  );
  assert.deepEqual(data, {
    version: 1,
    simulator_port: 18020,
    console_port: Number(new URL(page.url()).port),
  });
  await file.delete();
}
async function check(page, fixture) {
  const errors = [];
  page.on("pageerror", () => errors.push("uncaught exception"));
  // Browser network diagnostics have no script arguments. Never echo script logs.
  page.on("console", (message) => {
    if (message.args().length) errors.push("unexpected script log");
  });
  page.setDefaultTimeout(15000);
  await page.route("**/*", (route) => forward(route, fixture));
  await page.goto(fixture.origin);
  await page
    .context()
    .addCookies([
      { url: "http://127.0.0.1:18010", name: "simulator", value: "fictional" },
    ]);
  const button = (name) => page.getByRole("button", { name, exact: true });
  const field = (name) => page.getByLabel(name, { exact: true });
  const click = (name) => button(name).click();
  const verify = async () => {
    assert.equal(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
      true,
    );
  };
  const password = randomBytes(20).toString("hex");
  await field("Operator name").waitFor();
  if (process.argv[3])
    await page.screenshot({
      path: process.argv[3] + "/entry-" + page.viewportSize().width + ".png",
    });
  await verify();
  await page.keyboard.press("Tab");
  assert.equal(
    await page.evaluate(() => document.activeElement.tagName),
    "INPUT",
  );
  await click("Set up or join");
  await field("Setup or invitation code").fill(fixture.code);
  await field("Operator name").fill("owner");
  await field("Password").fill(password);
  await click("Continue");
  const seed = await page.getByTestId("seed").innerText();
  await page.waitForFunction(() => document.activeElement.tagName === "H1");
  await verify();
  page.once("dialog", (dialog) => dialog.dismiss());
  await click("Back to sign in");
  await field("Authenticator code").fill(otp(seed));
  await click("Verify code");
  const recovery = await page
    .getByTestId("codes")
    .locator("li")
    .first()
    .innerText();
  await verify();
  assert.ok(
    await page
      .getByTestId("codes")
      .locator("li")
      .first()
      .evaluate(
        (el) =>
          el.clientHeight < parseFloat(getComputedStyle(el).lineHeight) * 1.5,
      ),
  );
  assert.equal(await button("Open console").isDisabled(), true);
  await page.getByRole("checkbox").check();
  await click("Open console");
  await page.getByRole("button", { name: "Settings", exact: true }).click();
  await checkSettings(page);
  await page.route(
    "**/api/v1/preview",
    (route) => route.fulfill({ status: 401, body: "{}" }),
    { times: 1 },
  );
  await click("Check settings");
  await page.getByText(/session has ended/).waitFor();
  await recover(page, recovery, password);
  await monitor(
    page,
    async () => {
      const other = await page.context().newPage();
      other.setDefaultTimeout(15000);
      await other.route("**/*", (route) => forward(route, fixture));
      await other.goto(fixture.origin);
      return other;
    },
    otp,
  );
  await click("Audit");
  await page.getByText("Initial setup").waitFor();
  await page.route("**/api/v1/logout", (route) => route.abort());
  await click("Sign out");
  await page.getByText(/signed out locally/i).waitFor();
  assert.equal(await button("Audit").count(), 0);
  assert.deepEqual(errors, []);
}
async function recover(page, recovery, password) {
  const button = (name) => page.getByRole("button", { name, exact: true });
  const field = (name) => page.getByLabel(name, { exact: true });
  const click = (name) => button(name).click();
  await click("Recover access");
  await field("Recovery code").fill(recovery);
  await field("Operator name").fill("owner");
  await field("Password").fill(password);
  await click("Continue");
  const seed = await page.getByTestId("seed").innerText();
  if (Date.now() % 30000 > 26500)
    await new Promise((resolve) =>
      setTimeout(resolve, 30050 - (Date.now() % 30000)),
    );
  const tick = Math.floor(Date.now() / 30000);
  await field("Authenticator code").fill(otp(seed, tick - 1));
  await click("Verify code");
  await page.getByRole("checkbox").check();
  await click("Open console");
  await button("Sign out").waitFor();
  assert.equal(
    await page.evaluate(() => localStorage.length + sessionStorage.length),
    0,
  );
  assert.deepEqual(
    (await page.context().cookies()).map((c) => c.name),
    ["simulator"],
  );
  const other = await page.context().newPage();
  await other.route("**/*", async (route) => {
    const headers = await route.request().allHeaders();
    assert.equal(headers.authorization, undefined);
    assert.equal(headers.cookie, "simulator=fictional");
    await route.fulfill({
      contentType: "text/html",
      body: "<p>Simulator fixture</p>",
    });
  });
  await other.goto("http://127.0.0.1:18010/");
  assert.equal(
    await other.evaluate(() => localStorage.length + sessionStorage.length),
    0,
  );
  await other.close();
  await click("Sign out");
  await page.reload();
  await button("Sign in").waitFor();
  await field("Operator name").fill("owner");
  await field("Password").fill(password + "wrong");
  await field("Authenticator code").fill("000000");
  await click("Sign in");
  await page.getByRole("alert").waitFor();
  await field("Password").fill(password);

  await field("Authenticator code").fill(otp(seed));
  await click("Sign in");
  await page.getByText("Recording healthy", { exact: true }).waitFor();
}

for (const width of [1280, 375]) {
  const child = spawn("python3", ["-B", "tests/fixture.py"], {
    stdio: ["ignore", "pipe", "inherit"],
  });
  const lines = createInterface({ input: child.stdout });
  let browser;
  try {
    const line = await lines[Symbol.asyncIterator]().next();
    if (line.done) throw Error("fixture stopped");
    const fixture = JSON.parse(line.value);
    browser = await chromium.launch({ executablePath: process.argv[2] });
    const context = await browser.newContext({
      viewport: { width, height: 820 },
      reducedMotion: width < 400 ? "reduce" : "no-preference",
    });
    await check(await context.newPage(), fixture);
    console.log("Console flow passed", width);
  } finally {
    await browser?.close();
    if (child.exitCode === null) {
      child.kill("SIGINT");
      await once(child, "exit");
    }
  }
}
