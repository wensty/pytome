const assert = require("node:assert/strict");
const { resolve } = require("node:path");
const { pathToFileURL } = require("node:url");
const { test } = require("node:test");
const { chromium } = require("playwright-core");

const site = process.env.SITE_URL || pathToFileURL(resolve("build/site/index.html")).href;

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
