const test = require("node:test");
const assert = require("node:assert/strict");
require("../build/site/data.js");
require("../build/site/logic.js");
const { calculate, initial, filterRequests } = Alchemy;
test("perfect haggle uses both sides before rounding and adds the bonus to the floored deal", () => {
  const { settleDeal } = Alchemy;
  assert.deepEqual(Alchemy.haggleRates, [0, 20, 30, 40, 45, 50]);
  assert.deepEqual(
    Alchemy.haggleRates.map((_, i) => settleDeal(42.75, 0, i).net),
    [42, 50, 54, 59, 61, 63]
  );
  assert.deepEqual(
    Alchemy.haggleRates.map((_, i) => settleDeal(0, 77.2, i).net),
    [-78, -63, -55, -48, -44, -40]
  );
  assert.deepEqual(settleDeal(20.75, 8.875, 2), { before: 11, bonus: 8, net: 19 });
  assert.equal(settleDeal(3, 0, 1).bonus, 0);
  assert.equal(settleDeal(10, 0, 2).bonus, 3);
  assert.equal(settleDeal(10000, 0, 1).bonus, 1999);
});
test("buy and sell use independent levels, with the shop discount before the batch haggle", () => {
  const p = { ...initial(), sellHaggle: 4, buyHaggle: 5, trade: 20, bulk: 7, discount: 1 };
  p.items.push({ id: 60, qty: 1 });
  const r = calculate(TOME, p);
  assert.equal(r.sale.net, 72);
  assert.deepEqual(r.purchase, { before: -58, bonus: 28, net: -30 });
  assert.equal(r.half, (30 + 3 * 0.18) / 5);
  p.extras = [{ kind: "dull" }, { kind: "main", value: 25 }];
  p.saleOnly = true;
  const sale = calculate(TOME, p);
  assert.deepEqual(sale.bonuses, [1, 2]);
  assert.equal(sale.sale.net, 145);
  assert.equal(sale.purchase, undefined);
  assert.equal(sale.full, undefined);
  p.target = "merchant";
  assert.equal(calculate(TOME, p).sale.net, 14);
});
test("compatible additions are the directed intersection, excluding all mains", () => {
  const relation = (mains, id) => Alchemy.relation(TOME.compatibility, mains, id);
  assert.equal(relation([], 5), -1);
  assert.equal(relation([0], 2), 1);
  assert.equal(relation([2], 0), 0);
  assert.equal(relation([0, 2], 2), -1);
  assert.equal(relation([0, 2], 4), 0);
  assert.equal(relation([0, 2], 5), 1);
  assert.equal(relation([0, 2, 17], 5), 0);
  assert.equal(relation([40], 5), 1);
});
test("single sale, batch discount ties, ingredient purchase and requests", () => {
  const recipe = initial();
  const r = calculate(TOME, recipe);
  assert.deepEqual([r.customer, r.merchant, r.full, r.half], [25, 5, 78, 39]);
  Object.assign(recipe, { bulk: 7, trade: 20, promo: 5, sell: 2, demand: 2 });
  const batch = calculate(TOME, recipe);
  assert.equal(batch.full, 116 / 5);
  assert.equal(batch.half, 58 / 5);
  assert.equal(batch.merchant, 15);
  assert.equal(batch.customer, 62.5);
  recipe.extras = [{ kind: "dull" }, { kind: "main", value: 25 }, { kind: "strong" }];
  assert.equal(calculate(TOME, recipe).customer, 281.25);
  recipe.items.push({ id: 60, qty: 425 });
  assert.equal(calculate(TOME, recipe).customer, 187.5);
  // At level 2, 5 x 1.25 saved rounds to 6. The purchase covers 19 units.
  recipe.items = [{ id: 25, qty: 5 }];
  recipe.bulk = 2;
  assert.equal(calculate(TOME, recipe).full, Math.ceil(19 * 38.6) / 5);
  recipe.items = [{ id: 25, qty: 3 }];
  assert.equal(calculate(TOME, recipe).full, Math.ceil(11 * 38.6) / 5);
});
test("base price floors once before multiplying the offer", () => {
  const p = initial();
  p.effects = [{ id: 3, tier: 2, want: true }];
  const single = calculate(TOME, p);
  assert.equal(single.customerBase, 171);
  assert.equal(single.customer, 42.75);
  p.effects.push({ id: 7, tier: 2, want: true });
  assert.equal(calculate(TOME, p).customerBase, 476);
});
test("trade level, popularity, yesterday's sales and buyer-specific modifiers", () => {
  const p = { ...initial(), trade: 10 };
  const r = calculate(TOME, p);
  assert.equal(r.customer, 33.333335876464844);
  assert.equal(r.merchant, 6.6666669845581055);
  assert.equal(r.full, 58);
  Object.assign(p, { trade: 0, popular: 2, demand: 2, soldYesterday: 5 });
  assert.ok(Math.abs(calculate(TOME, p).customer - 30) < 1e-5);
  Object.assign(p, { difficulty: 0, extras: [{ kind: "exclude", value: 0 }] });
  assert.ok(Math.abs(calculate(TOME, p).customer - 90) < 1e-5);
  assert.equal(calculate(TOME, p).merchant, 5);
  Object.assign(p, {
    trade: 3,
    difficulty: 1,
    popular: 16,
    talent: 3,
    promo: 5,
    sell: 2,
    soldYesterday: 18,
    extras: [],
  });
  assert.equal(calculate(TOME, p).customer, 60.81080627441406);
  assert.equal(calculate(TOME, p).merchant, 8.108107566833496);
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
  assert.equal(result.customer, 52.5);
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
