const assert = require("node:assert/strict");
const { resolve } = require("node:path");
const { pathToFileURL } = require("node:url");
const { test } = require("node:test");
const { chromium } = require("playwright-core");

const site = process.env.SITE_URL || pathToFileURL(resolve("build/site/index.html")).href;

test("main effects intersect, filters combine and the complete matrix stays accessible", async (t) => {
  const browser = await chromium.launch({ channel: "chrome" });
  t.after(() => browser.close());
  for (const [width, locale] of [
    [1340, "en-US"],
    [390, "zh-CN"],
  ]) {
    const page = await browser.newPage({ viewport: { width, height: 870 }, locale });
    page.setDefaultTimeout(5000);
    await page.goto(site + "#compatibility");
    const matrix = page.locator(".matrix");
    await matrix.waitFor();
    assert.equal(await matrix.locator("td").count(), 41 * 41);
    await page.click('.tools [data-id="compat"]');
    await page.fill("#find", "冰霜");
    await page.click('.choices [data-id="2"]');
    assert.equal(await page.locator('.choices [data-id="2"]').getAttribute("aria-pressed"), "true");
    await page.click('.selection [data-act="close"]');
    await page.waitForSelector('.focus [data-id="2"]');
    const ids = () =>
      page
        .locator('[data-relation="1"] button')
        .evaluateAll((els) => els.map((el) => Number(el.dataset.id)).sort((a, b) => a - b));
    assert.deepEqual(await ids(), [5, 11, 13, 18, 19, 21, 26, 31, 33, 34, 35, 38]);
    assert.equal(await page.locator('[data-relation="0"] button').count(), 27);
    assert.equal(await matrix.locator("tr.active").count(), 2);
    assert.equal(await matrix.locator(".match").count(), 12);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
    await page.selectOption('[data-f="relation"]', "1");
    await page.selectOption('[data-f="group"]', "Universal");
    assert.equal(await page.locator(".effect-type strong").innerText(), "Universal");
    assert.equal(await page.locator('[data-f="group"] option:checked').innerText(), "Universal");
    assert.deepEqual(await ids(), [13, 18, 33, 35, 38]);
    await page.fill("#search", "照明");
    assert.deepEqual(await ids(), [13]);
    await page.click('[data-act="request"][data-id="13"]');
    assert.equal(await page.locator('.focus [data-act="toggleMain"]').count(), 1);
    await page.click('.focus [data-id="13"]');
    assert.equal(await matrix.locator("td").count(), 41 * 41);
    assert.equal(await matrix.locator("tr.active").count(), 0);
    await page.click('.matrix [data-id="40"]');
    assert.equal(await matrix.locator("tr.active").count(), 1);
    await page.close();
  }
});

test("the receipt separates fractional offers, settlement and estimated costs", async (t) => {
  const browser = await chromium.launch({ channel: "chrome" });
  t.after(() => browser.close());
  const page = await browser.newPage({ locale: "zh-CN" });
  await page.goto(site + "#profit");
  await page.click(".settings summary");
  await page.fill('[data-stat="trade"]', "10");
  const receipt = () => page.locator("#receipt").innerText();
  assert.match(await receipt(), /顾客报价\s+33\.3333 G/);
  assert.match(await receipt(), /单瓶结算\s+33 G/);
  assert.match(await receipt(), /每瓶成本估算\s+58 G/);
  await page.click('[data-act="target"][data-id="merchant"]');
  assert.match(await receipt(), /单瓶结算\s+6 G/);
  await page.fill('[data-stat="demand"]', "2");
  await page.fill('[data-stat="soldYesterday"]', "10");
  assert.match(await receipt(), /顾客报价\s+40 G/);
  assert.match(await receipt(), /单瓶结算\s+6 G/);
  await page.click('[data-act="reset"]');
  await page.fill('[data-stat="talent"]', "60");
  assert.match(await receipt(), /顾客报价\s+39\.99999/);
  assert.match(await receipt(), /单瓶结算\s+39 G/);
});

test("filtering effect elements keeps the page and table aligned when scrollbars disappear", async (t) => {
  const browser = await chromium.launch({ channel: "chrome", ignoreDefaultArgs: ["--hide-scrollbars"] });
  t.after(() => browser.close());
  const page = await browser.newPage({ viewport: { width: 1340, height: 1000 } });
  await page.goto(site + "#elements");
  await page.click('[data-act="mode"][data-id="effect"]');
  const geometry = () =>
    page.evaluate(() => {
      const table = document.querySelector(".affinity");
      const header = document.querySelector("header").getBoundingClientRect();
      return [header.left, header.right, table.clientWidth];
    });
  const before = await geometry();
  assert.ok(await page.evaluate(() => document.documentElement.scrollHeight > window.innerHeight));
  await page.selectOption('[data-f="active"]', "0");
  assert.ok(await page.evaluate(() => document.documentElement.scrollHeight <= window.innerHeight));
  assert.deepEqual(await geometry(), before);
  await page.selectOption('[data-f="active"]', "");
  assert.deepEqual(await geometry(), before);
});

async function layout(page) {
  return page.locator(".affinity").evaluate((table) => ({
    scrollWidth: table.scrollWidth,
    columns: Array.from(table.querySelectorAll("thead th"), (th) => [th.offsetLeft, th.offsetWidth]),
    height: table.querySelector("tbody tr").offsetHeight,
  }));
}

test("element values keep their column geometry when revealing full precision", async (t) => {
  const browser = await chromium.launch({ channel: "chrome" });
  t.after(() => browser.close());
  for (const [width, locale] of [
    [1340, "zh-CN"],
    [390, "en-US"],
  ]) {
    const page = await browser.newPage({ viewport: { width, height: 900 }, locale });
    await page.goto(site + "#elements");
    for (const mode of ["normal", "short", "effect"]) {
      await page.click('[data-act="mode"][data-id="' + mode + '"]');
      await page.mouse.move(0, 0);
      const cell = page.locator(".affinity td[tabindex]").first();
      const full = cell.locator("small");
      const precise = await full.textContent();
      const rounded = Number(precise).toFixed(4);
      assert.notEqual(precise, rounded);
      assert.equal(await cell.innerText(), rounded);
      const before = await layout(page);
      await cell.hover();
      assert.equal(await cell.innerText(), precise);
      assert.deepEqual(await layout(page), before, locale + " " + mode + " hover");
      await cell.focus();
      await page.mouse.move(0, 0);
      assert.equal(await cell.innerText(), precise);
      assert.deepEqual(await layout(page), before, locale + " " + mode + " focus");
      await cell.blur();
      assert.equal(await cell.innerText(), rounded);
      assert.deepEqual(await layout(page), before, locale + " " + mode + " blur");
    }
    await page.close();
  }
});

test("Chinese effect names, aliases and former names lead to the same effect", async (t) => {
  const browser = await chromium.launch({ channel: "chrome" });
  t.after(() => browser.close());
  const page = await browser.newPage({ locale: "zh-CN" });
  await page.goto(site + "#elements");
  await page.click('[data-act="mode"][data-id="effect"]');
  const effects = await page.evaluate(() =>
    TOME.effects.map((e, i) => ({ english: e.name, name: zh[i], aliases: (alt[i] || "").split(/\s+/).filter(Boolean) }))
  );
  assert.equal(effects.length, 41);
  const search = page.locator("#search");
  for (const [id, { english, name, aliases }] of effects.entries()) {
    assert.ok(name, english);
    const chip = page
      .locator(".affinity tbody .chip")
      .filter({ has: page.locator('img[src="icons/e' + id + '.png"]') });
    for (const term of [name, ...aliases]) {
      await search.fill(term);
      assert.equal(await chip.textContent({ timeout: 2000 }), name, term + " → " + english);
    }
  }
});
