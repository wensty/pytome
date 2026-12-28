const test = require("node:test");
const assert = require("node:assert/strict");
require("../build/site/data.js");
require("../build/site/logic.js");
const { calculate, initial, filterRequests } = Alchemy;
test("V3.1 revenue, pricing, five-bottle ingredient rounding and requests", () => {
  const recipe = initial();
  const r = calculate(TOME, recipe);
  assert.deepEqual([r.customer, r.merchant, r.full, r.half], [25, 5, 78, 39]);
  Object.assign(recipe, { bulk: 7, trade: 20, promo: 5, sell: 2, demand: 2 });
  const batch = calculate(TOME, recipe);
  assert.equal(batch.full, 24);
  assert.equal(batch.merchant, 15);
  assert.equal(batch.customer, 62);
  recipe.extras = [{ kind: "dull" }, { kind: "main", value: 25 }, { kind: "strong" }];
  assert.equal(calculate(TOME, recipe).customer, 281);
  recipe.items.push({ id: 60, qty: 425 });
  assert.equal(calculate(TOME, recipe).customer, 187);
  recipe.model = "python";
  assert.equal(calculate(TOME, recipe).customer, 187.5);
});
test("directional penalties, wanted effects and tier bonuses", () => {
  const p = initial();
  p.effects = [
    { id: 0, tier: 1, want: false },
    { id: 2, tier: 3, want: true },
  ];
  p.extras = [{ kind: "strong" }];
  const result = calculate(TOME, p);
  assert.deepEqual(
    result.rated.map((e) => e.effective),
    [1, 2]
  );
  assert.equal(result.customer, 35);
  assert.equal(result.merchant, 9);
  p.effects[1].tier = 1;
  assert.equal(calculate(TOME, p).accepted, false);
});
test("search folds punctuation, joins story and effect filters and distinguishes unknown karma", () => {
  const rows = [
    { search: "I’m... a Mage!", effects: [1, 2], karma: 3, group: "Story" },
    { search: "I'm a mage", effects: [1], karma: null, group: "Story" },
  ];
  const f = { query: "i'm MAGE", effects: [], group: "Story" };
  assert.equal(filterRequests(rows, f).length, 2);
  assert.deepEqual(filterRequests(rows, { ...f, effects: [2, 1] }), [rows[0]]);
  assert.deepEqual(filterRequests(rows, { ...f, karma: "-" }), []);
});
