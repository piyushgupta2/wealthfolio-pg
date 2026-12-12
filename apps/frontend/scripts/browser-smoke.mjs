import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import { randomUUID } from "node:crypto";
import { once } from "node:events";
import { chromium, firefox, request, webkit } from "playwright";

const engines = { chromium, firefox, webkit };
const engine = process.argv[2] ?? "chromium";
assert.ok(Object.hasOwn(engines, engine), "Choose chromium, firefox, or webkit.");
const port = String(8012 + Object.keys(engines).indexOf(engine));
const origin = "http://127.0.0.1:" + port;
const accountId = randomUUID();
const accountName = "Browser smoke account";
const amount = "12345.67";
const symbol = "SMOKE";
const markedPrice = "876.54";
const benchmarkView = "Browser smoke benchmark";
const day = new Date().toISOString().slice(0, 10);
const env = {
  ...process.env,
  WEALTHFOLIO_MODE: "local",
  WEALTHFOLIO_ORIGIN: origin,
  WEALTHFOLIO_PROJECT: "demo-wf-smoke-" + randomUUID().slice(0, 8),
};
const routes = [
  ["/", "Portfolio overview"],
  ["/dashboard", "Portfolio overview"],
  ["/insights", "Insights"],
  ["/activities", "Activities"],
  ["/accounts", "Accounts"],
  ["/accounts/" + accountId, accountName],
  ["/holdings", "Holdings"],
  ["/import", "Import activities"],
  ["/balance-sheet", "Balance sheet"],
  ["/health", "Data health"],
  ["/goals", "Planning"],
  ["/assistant", "Portfolio assistant"],
  ["/markets", "Market data"],
  ["/settings", "Settings"],
  ["/settings/accounts", "Accounts"],
  ["/settings/appearance", "Appearance"],
  ["/settings/market-data", "Market data"],
  ["/not-a-workspace-route", "Page unavailable"],
];

async function waitForServer(server) {
  let logs = "";
  let startup;
  try {
    await new Promise((resolve, reject) => {
      startup = setTimeout(() => reject(new Error(`Server startup timed out\n${logs}`)), 15_000);
      server.once("error", reject);
      server.once("exit", (code) => reject(new Error(`Server exited (${code})\n${logs}`)));
      server.stderr.on("data", (data) => {
        logs = (logs + data).slice(-4096);
        if (logs.includes(`Uvicorn running on ${origin}`)) resolve();
      });
    });
  } finally {
    clearTimeout(startup);
  }
}

async function seedWorkspace() {
  const api = await request.newContext({ baseURL: origin, extraHTTPHeaders: { Origin: origin } });
  try {
    const settings = await api.put("/api/v1/settings", {
      data: { baseCurrency: "USD", timezone: "UTC" },
    });
    assert.equal(settings.status(), 200, "Save demo settings");
    const account = await api.post("/api/v1/accounts", {
      data: {
        id: accountId,
        name: accountName,
        accountType: "SECURITIES",
        currency: "USD",
        trackingMode: "TRANSACTIONS",
      },
    });
    assert.equal(account.status(), 201, "Create demo account");
    const activity = await api.post("/api/v1/activities", {
      data: {
        accountId,
        activityDate: day,
        activityType: "DEPOSIT",
        amount,
        currency: "USD",
        operationId: randomUUID(),
      },
    });
    assert.equal(activity.status(), 201, "Create demo deposit");
    const asset = await api.post("/api/v1/assets", {
      data: { symbol, kind: "EQUITY", currency: "USD", venue: "XNAS" },
    });
    assert.equal(asset.status(), 200, "Create demo instrument");
    const { id: assetId } = await asset.json();
    const purchase = await api.post("/api/v1/activities", {
      data: {
        accountId,
        activityDate: day,
        activityType: "BUY",
        assetId,
        quantity: "3",
        unitPrice: "100",
        currency: "USD",
        operationId: randomUUID(),
      },
    });
    assert.equal(purchase.status(), 201, "Buy the demo instrument");
    const override = await api.put("/api/v1/market-data/override", {
      data: { key: "price:" + assetId, day, value: markedPrice },
    });
    assert.equal(override.status(), 204, "Mark the demo instrument");
    const benchmark = await api.post("/api/v1/assets", {
      data: { symbol: "SMKBENCH", kind: "ETF", currency: "USD", venue: "XNAS" },
    });
    assert.equal(benchmark.status(), 200, "Create demo benchmark");
    const { id: benchmarkId } = await benchmark.json();
    const savedView = await api.put("/api/v1/dashboard/views/" + randomUUID(), {
      data: { name: benchmarkView, accounts: [accountId], benchmark: benchmarkId },
    });
    assert.equal(savedView.status(), 200, "Create benchmark view before publication");
    const previousDay = new Date(Date.parse(day) - 86_400_000).toISOString().slice(0, 10);
    for (const [date, value] of [
      [previousDay, "100"],
      [day, "110"],
    ]) {
      const mark = await api.put("/api/v1/market-data/override", {
        data: { key: "price:" + benchmarkId, day: date, value },
      });
      assert.equal(mark.status(), 204, "Seed benchmark opening and closing prices");
    }
    const accepted = await api.post("/api/v1/portfolio/rebuild", { data: {} });
    assert.equal(accepted.status(), 202, "Queue the demo rebuild");
    const { statusUrl } = await accepted.json();
    const rebuilt = JSON.parse(
      execFileSync("python", ["-m", "wealthfolio_api.portfolio_job", "--as-of", day], {
        env,
        encoding: "utf8",
        timeout: 45_000,
      }),
    );
    assert.equal(rebuilt.state, "complete");
    const status = await api.get(statusUrl);
    assert.equal((await status.json()).state, "complete", "Worker completed the queued rebuild");
    return assetId;
  } finally {
    await api.dispose();
  }
}

async function checkWorkspacePrivacy(browser, assetId) {
  const page = await browser.newPage({ viewport: { width: 1440, height: 844 }, locale: "en-US" });
  page.setDefaultTimeout(10_000);
  const main = page.getByRole("main", { name: "Workspace content" });
  const netWorth = /14,675\.29/;
  const positionValue = /2,629\.62/;
  const activityValue = /12,345\.67/;
  const manualValue = /876\.54/;
  const hiddenValues = /14,675\.29|2,629\.62|12,345\.67|876\.54|18\.87%/;
  const selectedPeriodReturn = main
    .getByText("Time-weighted return · selected period", { exact: true })
    .locator("..");
  const marketPath = `/markets?asset=${assetId}&symbol=${symbol}`;
  const hide = main.getByRole("button", { name: "Hide Balance" });
  const show = main.getByRole("button", { name: "Show Balance" });
  const writes = [];
  page.on("request", (req) => {
    const url = new URL(req.url());
    if (url.origin === origin && url.pathname.startsWith("/api/") && req.method() !== "GET") {
      writes.push(`${req.method()} ${url.pathname}`);
    }
  });
  async function assertMasked() {
    await show.waitFor();
    assert.doesNotMatch(await main.innerText(), hiddenValues);
    assert.doesNotMatch(await main.ariaSnapshot(), hiddenValues);
    assert.equal(await main.getByText(hiddenValues).count(), 0);
    const annotations = await main
      .locator("[aria-label], [title], svg title")
      .evaluateAll((nodes) =>
        nodes
          .flatMap((node) => [
            node.getAttribute("aria-label"),
            node.getAttribute("title"),
            node.localName === "title" ? node.textContent : null,
          ])
          .join("\n"),
      );
    assert.doesNotMatch(annotations, hiddenValues);
  }
  try {
    await page.goto(origin + "/dashboard");
    const summary = main.getByRole("region", { name: "Portfolio summary" });
    await summary.getByTestId("portfolio-balance-value").getByText(netWorth).waitFor();
    await main.getByRole("button", { name: "Net worth", exact: true }).click();
    await main.getByText(/Published net worth from/).waitFor();
    await hide.press("Enter");
    await main.getByText("Portfolio chart hidden while privacy mode is on.").waitFor();
    await assertMasked();

    await page.goto(origin + "/insights");
    await selectedPeriodReturn.getByText("Hidden", { exact: true }).waitFor();
    await main.getByRole("button", { name: "Net worth", exact: true }).click();
    await main.getByText("Chart hidden while privacy mode is on.").waitFor();
    await assertMasked();
    await main.getByRole("button", { name: "Allocation", exact: true }).click();
    await main.getByText("Treemap hidden while privacy mode is on.").waitFor();
    await assertMasked();

    await page.goto(origin + "/holdings");
    const holdings = main.getByRole("region", { name: "Portfolio positions" });
    await holdings.getByRole("row").filter({ hasText: symbol }).waitFor();
    await assertMasked();

    await page.goto(origin + "/activities?account=" + accountId);
    const deposit = main.getByRole("button", { name: /DEPOSIT/ });
    await deposit.getByText("Hidden", { exact: true }).waitFor();
    await assertMasked();

    await page.goto(origin + marketPath);
    const latest = main.getByRole("region", { name: "Market series" });
    const history = main.getByRole("region", { name: "Market history controls" });
    await latest.getByText(/Effective .* Manual override/).waitFor();
    await main.getByRole("button", { name: "Load history" }).click();
    await history.getByText("Manual override", { exact: true }).waitFor();
    assert.doesNotMatch(
      await main.innerText(),
      manualValue,
      "Market data must mask the private override",
    );
    assert.equal(await main.getByRole("textbox", { name: "Manual value" }).count(), 0);
    await assertMasked();
    await show.click();
    await latest.getByText(manualValue).waitFor();
    await history.getByText(manualValue).waitFor();

    await page.goto(origin + "/holdings");
    await holdings.getByText(positionValue).first().waitFor();
    await page.goto(origin + "/activities?account=" + accountId);
    await deposit.getByText(activityValue).waitFor();
    await page.goto(origin + "/dashboard");
    await summary.getByTestId("portfolio-balance-value").getByText(netWorth).waitFor();
    await page.goto(origin + "/insights");
    await selectedPeriodReturn.getByText("18.87%", { exact: true }).waitFor();
    await main.getByLabel("Portfolio view").selectOption({ label: benchmarkView });
    const benchmarkReturn = main.getByText("Benchmark price return", { exact: true }).locator("..");
    await benchmarkReturn.getByText("10.00%", { exact: true }).waitFor();
    await selectedPeriodReturn.getByText("18.87%", { exact: true }).waitFor();
    assert.deepEqual(writes, [], "Privacy toggles should never write to the workspace");
    console.log(`${engine}: workspace privacy masks and restores published financial values`);
  } finally {
    await page.close();
  }
}

async function checkMarketScopes(browser, assetId) {
  const page = await browser.newPage({ viewport: { width: 390, height: 844 }, locale: "en-US" });
  page.setDefaultTimeout(10_000);
  const dateFromToday = (offset) =>
    new Date(Date.parse(day) + offset * 86_400_000).toISOString().slice(0, 10);
  const history = page.getByRole("region", { name: "Market history controls" });
  const load = history.getByRole("button", { name: "Load history" });
  const from = history.getByLabel("History from");
  const to = history.getByLabel("History to");
  const mark = history.getByText(markedPrice, { exact: true });
  const editor = page.getByRole("region", { name: "Manual override", exact: true });
  const draft = editor.getByRole("textbox", { name: "Manual value" });

  try {
    await page.goto(origin + `/markets?asset=${assetId}&symbol=${symbol}`);
    await load.click();
    await mark.waitFor();
    await to.fill(dateFromToday(-1));
    assert.equal(
      await mark.count(),
      0,
      "Editing the range must hide observations from the previous range",
    );
    await load.click();
    await history.getByText("No observations in this window.").waitFor();

    await from.fill(day);
    await history.getByText("Choose a history end date on or after the start date.").waitFor();
    assert.equal(await load.isDisabled(), true);
    await to.fill(dateFromToday(1));
    await history.getByText("Market history ends no later than today.").waitFor();
    assert.equal(await load.isDisabled(), true);
    await to.fill(day);
    await from.fill(dateFromToday(-366));
    await history.getByText("Choose a history window of at most 366 days.").waitFor();
    assert.equal(await load.isDisabled(), true);
    await from.fill(dateFromToday(-365));

    await page.route(
      "**/api/v1/market-data/history?*",
      (route) =>
        route.fulfill({
          status: 503,
          json: { code: "storage_unavailable", message: "Synthetic history failure" },
        }),
      { times: 1 },
    );
    await load.click();
    await history.getByRole("alert").getByText("Synthetic history failure").waitFor();
    await load.click();
    await mark.waitFor();

    await draft.fill("999.99");
    await editor.getByLabel("Override date").fill(dateFromToday(-1));
    assert.equal(
      await draft.inputValue(),
      "",
      "Changing the override date must clear the draft value",
    );
    const search = page.getByLabel("Find instrument by symbol");
    const instrument = page.getByLabel("Instrument", { exact: true });
    await draft.fill("999.99");
    await search.fill("UNKNOWN-SMOKE");
    await search.press("Tab");
    assert.equal(await instrument.inputValue(), "");
    assert.equal(await load.isDisabled(), true);
    assert.equal(await editor.getByRole("button", { name: "Save override" }).isDisabled(), true);

    await search.fill(symbol);
    await search.press("Tab");
    await instrument.selectOption(assetId);
    await draft.fill("999.99");
    await page.getByLabel("Series", { exact: true }).selectOption("fx");
    await page.getByLabel("From currency").selectOption("USD");
    await page.getByLabel("To currency").selectOption("INR");
    assert.equal(await draft.inputValue(), "", "Changing the series must clear the draft value");
    const save = editor.getByRole("button", { name: "Save override" });
    const remove = editor.getByRole("button", { name: "Remove override" });
    assert.equal(await save.isDisabled(), true);
    await draft.fill("83.125");
    await save.click();
    await editor.getByText(/Override updated/).waitFor();
    const savedDay = dateFromToday(-1);
    const fxHistory =
      "/api/v1/market-data/history?" +
      new URLSearchParams({
        key: "fx:USD-INR",
        start: savedDay,
        end: savedDay,
      });
    const saved = await page.request.get(origin + fxHistory);
    assert.equal(saved.status(), 200);
    assert.deepEqual(
      (await saved.json()).map(({ day, value }) => [day, value]),
      [[savedDay, "83.125"]],
    );
    const deletion = page.waitForResponse(
      (response) =>
        response.url().includes("/api/v1/market-data/override") &&
        response.request().method() === "DELETE",
    );
    await remove.click();
    assert.equal((await deletion).status(), 204);
    assert.deepEqual(await (await page.request.get(origin + fxHistory)).json(), []);

    const instrumentHistory =
      "/api/v1/market-data/history?" +
      new URLSearchParams({
        key: "price:" + assetId,
        start: day,
        end: day,
      });
    assert.deepEqual(
      (await (await page.request.get(origin + instrumentHistory)).json()).map(({ value }) => value),
      [markedPrice],
    );
    console.log(`${engine}: market history and override drafts use the selected series and dates`);
  } finally {
    await page.close();
  }
}

async function checkAccountDeepLinks(browser) {
  const id = "ffffffff-ffff-4fff-bfff-ffffffffffff";
  const name = "Account beyond the first page";
  const api = await request.newContext({ baseURL: origin, extraHTTPHeaders: { Origin: origin } });
  const page = await browser.newPage({ viewport: { width: 390, height: 844 }, locale: "en-US" });
  page.setDefaultTimeout(6000);
  const main = page.getByRole("main", { name: "Workspace content" });
  try {
    for (let index = 0; index <= 50; index++) {
      const response = await api.post("/api/v1/accounts", {
        data: {
          id: index === 50 ? id : `00000000-0000-4000-8000-${String(index).padStart(12, "0")}`,
          name: index === 50 ? name : `Pagination fixture ${index}`,
          accountType: "CASH",
          currency: "USD",
          trackingMode: "TRANSACTIONS",
        },
      });
      assert.equal(response.status(), 201, "Create paginated account fixture");
    }
    const first = await (await api.get("/api/v1/accounts")).json();
    assert.ok(first.nextCursor && first.items.every((item) => item.id !== id));

    const reads = [];
    const recordAccountRead = (req) => {
      const url = new URL(req.url());
      if (req.method() === "GET" && url.pathname.startsWith("/api/v1/accounts")) {
        reads.push(url.pathname);
      }
    };
    page.on("request", recordAccountRead);
    await page.goto(origin + "/accounts/" + id);
    await main.getByRole("heading", { name, exact: true, level: 1 }).waitFor();
    await main.getByRole("button", { name: "Add activity" }).waitFor();
    page.off("request", recordAccountRead);
    assert.deepEqual(
      reads,
      ["/api/v1/accounts/" + id],
      "Account detail should make one targeted read",
    );

    await main.getByRole("link", { name: "View account holdings" }).click();
    await main.getByRole("option", { name, exact: true }).waitFor({ state: "attached" });
    assert.equal(await main.getByLabel("Portfolio scope").inputValue(), id);

    await page.goto(origin + "/import?account=" + id);
    await main.getByRole("option", { name, exact: true }).waitFor({ state: "attached" });
    const target = main.getByLabel("Target account");
    assert.equal(await target.inputValue(), id);
    await main.getByLabel("Activity CSV").setInputFiles({
      name: "deep-link.csv",
      mimeType: "text/csv",
      buffer: Buffer.from(`date,type,currency,amount\n${day},DEPOSIT,USD,42.10\n`),
    });
    const preview = main.getByRole("button", { name: "Preview CSV" });
    const review = main.getByRole("region", { name: "Import preview" });
    await target.selectOption(first.items[0].id);
    await preview.click();
    await review.waitFor();
    await page.goBack();
    await main.getByRole("option", { name, exact: true }).waitFor({ state: "attached" });
    assert.equal(await target.inputValue(), id);
    await review.waitFor({ state: "hidden" });
    await preview.click();
    await review.getByRole("button", { name: "Confirm import" }).click();
    await review.getByRole("link", { name: "View account activities" }).click();

    await main.getByRole("option", { name, exact: true }).waitFor({ state: "attached" });
    assert.equal(await main.getByLabel("Account", { exact: true }).inputValue(), id);
    await main.getByRole("button", { name: "Add activity" }).waitFor();
    const deposit = main.getByRole("button", { name: /DEPOSIT/ }).getByText(/42\.10/);
    await deposit.waitFor();

    const archived = await api.put(`/api/v1/accounts/${id}/archive`, {
      data: { isArchived: true },
    });
    assert.equal(archived.status(), 200, "Archive the paginated account");
    await page.reload();
    await deposit.waitFor();
    assert.equal(await main.getByLabel("Account status").inputValue(), "true");
    assert.equal(await main.getByLabel("Account", { exact: true }).inputValue(), id);
    assert.equal(await main.getByRole("button", { name: "Add activity" }).count(), 0);
    await page.goto(origin + "/accounts/" + id);
    await main.getByText("USD · Archived", { exact: true }).waitFor();
    await deposit.waitFor();
    assert.equal(await main.getByRole("button", { name: "Add activity" }).count(), 0);
    console.log("Ledger, Holdings, and CSV import deep links passed beyond the first account page");
  } finally {
    await page.close();
    await api.dispose();
  }
}

async function checkViewport(browser, width) {
  const page = await browser.newPage({
    viewport: { width, height: width === 320 ? 640 : 844 },
    locale: "en-US",
  });
  page.setDefaultTimeout(10_000);
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("response", (response) => {
    const { origin: responseOrigin, pathname } = new URL(response.url());
    if (responseOrigin === origin && pathname.startsWith("/api/") && response.status() >= 400) {
      errors.push(`${response.request().method()} ${pathname} returned ${response.status()}`);
    }
  });
  const main = page.getByRole("main", { name: "Workspace content" });
  try {
    for (const [route, heading] of routes) {
      try {
        assert.equal((await page.goto(origin + route)).status(), 200);
        await main.getByRole("heading", { name: heading, exact: true, level: 1 }).waitFor();
        await page.waitForLoadState("networkidle");
        const layout = await main.evaluate((element) => ({
          document: document.documentElement.scrollWidth - window.innerWidth,
          main: element.scrollWidth - element.clientWidth,
        }));
        assert.deepEqual(layout, { document: 0, main: 0 }, "Horizontal overflow");
        assert.deepEqual(errors, []);
      } catch (error) {
        throw new Error(`${engine} ${width}px ${route}: ${error.message}`, { cause: error });
      }
    }

    await page.goto(origin + "/activities?account=" + accountId);
    const deposit = main.getByRole("button", { name: /DEPOSIT/ });
    await deposit.getByText(/12,345\.67/).waitFor();
    await main.getByRole("button", { name: "Hide Balance" }).click();
    await deposit.getByText("Hidden", { exact: true }).waitFor();
    assert.doesNotMatch(await deposit.ariaSnapshot(), /12,345\.67/);
    await page.reload();
    await main.getByRole("button", { name: "Show Balance" }).waitFor();
    await deposit.getByText("Hidden", { exact: true }).waitFor();

    await page.goto(origin + "/health");
    const allClear = main.getByText(
      "No issues found in the published portfolio and required market sources.",
    );
    await allClear.waitFor();
    await page.route("**/api/v1/market-data/status", (route) =>
      route.fulfill({
        json: { state: "expired", completed: 0, failed: 0, updatedAt: null, sources: {} },
      }),
    );
    await page.reload();
    await main.getByText("The latest market refresh expired.").waitFor();
    assert.equal(await allClear.count(), 0, "An expired market job must not report all clear");

    assert.deepEqual(errors, []);
    console.log(
      `${engine} ${width}px: ${routes.length} routes, activity privacy and market health passed`,
    );
  } finally {
    await page.close();
  }
}

async function checkKeyboardLedger(browser) {
  const page = await browser.newPage({ viewport: { width: 320, height: 640 }, locale: "en-US" });
  page.setDefaultTimeout(10_000);
  try {
    await page.goto(origin + "/activities?account=" + accountId);
    const main = page.getByRole("main", { name: "Workspace content" });
    const deposit = main.getByRole("button", { name: /DEPOSIT/ });
    await deposit.waitFor();
    // macOS WebKit follows Safari's default full-page tab navigation shortcut.
    await page.keyboard.press(
      engine === "webkit" && process.platform === "darwin" ? "Alt+Tab" : "Tab",
    );
    const skip = page.getByRole("link", { name: "Skip to content", exact: true });
    assert.equal(
      await skip.evaluate((element) => document.activeElement === element),
      true,
      "First Tab should focus the skip link",
    );
    const skipBounds = await skip.boundingBox();
    assert.ok(
      skipBounds && skipBounds.width > 1 && skipBounds.height > 1,
      "Skip link should be visible on focus",
    );
    await page.keyboard.press("Enter");
    assert.equal(
      await main.evaluate((element) => document.activeElement === element),
      true,
      "Skip link should focus the main region",
    );

    await deposit.focus();
    await page.keyboard.press("Enter");
    const dialog = page.getByRole("dialog", { name: "Activity details" });
    await dialog.getByRole("button", { name: "Edit", exact: true }).waitFor();
    await page.waitForFunction(
      (element) => element.contains(document.activeElement),
      await dialog.elementHandle(),
    );
    await page.keyboard.press("Escape");
    await dialog.waitFor({ state: "hidden" });
    await page.waitForFunction(
      (element) => document.activeElement === element,
      await deposit.elementHandle(),
    );
    console.log(`${engine} 320px: activity keyboard navigation passed`);
  } finally {
    await page.close();
  }
}

async function checkRightToLeft(browser) {
  const page = await browser.newPage({ viewport: { width: 320, height: 640 }, locale: "en-US" });
  page.setDefaultTimeout(10_000);
  try {
    await page.goto(origin + "/settings");
    await page.getByRole("combobox", { name: "Language", exact: true }).click();
    await page.getByRole("option", { name: "العربية", exact: true }).click();
    await page.locator("html[dir=rtl]").waitFor({ state: "attached" });
    await page.goto(origin + "/activities?account=" + accountId);
    await page.locator("html[dir=rtl]").waitFor({ state: "attached" });
    const activity = page.getByRole("button", { name: /DEPOSIT/ });
    const type = await activity.getByText("DEPOSIT", { exact: true }).boundingBox();
    const amount = await activity.getByText(/12,345\.67/).boundingBox();
    assert.ok(
      type && amount && amount.x + amount.width <= type.x,
      "RTL should place the amount to the left of the activity type",
    );
    assert.equal(
      await page
        .locator("main,[role=main]")
        .evaluate((element) => element.scrollWidth - element.clientWidth),
      0,
      "The RTL activity layout should fit a 320px viewport",
    );
    console.log(`${engine} 320px: Arabic language and RTL activity layout passed`);
  } finally {
    await page.close();
  }
}

assert.ok(process.env.FIRESTORE_EMULATOR_HOST, "Start the loopback Firestore emulator first.");
const server = spawn(
  "python",
  [
    "-m",
    "uvicorn",
    "wealthfolio_api.main:create_app",
    "--factory",
    "--host",
    "127.0.0.1",
    "--port",
    port,
    "--no-access-log",
  ],
  { env },
);
try {
  await waitForServer(server);
  const assetId = await seedWorkspace();
  const browser = await engines[engine].launch();
  try {
    for (const width of [1440, 390, 320]) await checkViewport(browser, width);
    await checkKeyboardLedger(browser);
    await checkRightToLeft(browser);
    await checkWorkspacePrivacy(browser, assetId);
    await checkMarketScopes(browser, assetId);
    await checkAccountDeepLinks(browser);
  } finally {
    await browser.close();
  }
} finally {
  if (server.exitCode === null && server.signalCode === null && server.pid) {
    server.kill();
    await once(server, "exit");
  }
}
