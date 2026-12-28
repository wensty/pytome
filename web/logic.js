/* Shared by the browser and the Node regression tests. */
globalThis.Alchemy = (() => {
  const norm = (s) =>
    String(s ?? "")
      .normalize("NFKC")
      .toLowerCase()
      .replace(/[^\p{L}\p{N}]+/gu, "");
  function matches(text, query) {
    const haystack = norm(text);
    return query
      .trim()
      .split(/\s+/)
      .every((term) => haystack.includes(norm(term)));
  }
  function filterRequests(rows, filter) {
    const { group, karma, effects, query } = filter;
    return rows.filter(
      (r) =>
        (!group || group === r.group) &&
        (!karma ||
          (r.karma != null && (karma === "+" ? r.karma >= 0 : karma === "-" ? r.karma <= 0 : r.karma === 0))) &&
        effects.every((id) => r.effects.includes(id)) &&
        matches(r.search, query)
    );
  }
  function relation(matrix, mains, extra) {
    if (!mains.length || mains.includes(extra)) return -1;
    return mains.every((id) => matrix[id][extra] === 1) ? 1 : 0;
  }
  const sum = (arr) => arr.reduce((a, b) => a + b, 0);
  // Match Unity's single-precision arithmetic through the final deal floor.
  const f = Math.fround;
  function popularity(level) {
    let multiplier = 1;
    for (const tier of [2, 5, 7, 10, 13, 15]) {
      if (level >= tier) multiplier = f(multiplier + f(0.1));
    }
    for (let i = 15; i < Math.min(level, 1014); i++) multiplier = f(multiplier + f(0.01));
    return multiplier;
  }
  const haggleRates = [0, 20, 30, 40, 45, 50];
  function haggleFloor(amount) {
    const whole = Math.floor(amount);
    return whole + (whole + 1 - amount < 0.0001 ? 1 : 0);
  }
  function settleDeal(sales, purchases, level = 0) {
    const before = Math.floor(f(f(sales) - f(purchases)));
    const rate = haggleRates[level] / 100;
    if (!rate) return { before, bonus: 0, net: before };
    // The game stores a multiplier. Only the achieved coefficient passes through decimal.
    const limit = f(f(1 + rate) - 1);
    const achieved = Math.min(1, f(f(rate) / limit));
    const gross = f(Math.abs(f(sales)) + Math.abs(f(purchases)));
    const maximum = haggleFloor(f(gross * limit));
    const bonus = haggleFloor(f(maximum * achieved));
    return { before, bonus, net: before + bonus };
  }
  function materialCost(items, prices, bulk, greed, buyHaggle, discountPrice) {
    const count = bulk ? 5 : 1;
    const discount = [0, 20, 25, 30, 35, 40, 45, 50][bulk];
    let purchase = 0,
      salts = 0;
    for (const { id, qty } of items) {
      const amount = count * qty;
      // The game rounds the discount down on a tie (2.5 saved means 3 used).
      const used = amount - Math.floor((amount * discount + 49) / 100);
      if (id >= 58) salts += used * prices[id].price;
      else {
        // The reference table lists the Classic purchase price at trading level 0.
        const unit = f(f(prices[id].price / 4) * greed);
        purchase = f(purchase + f(unit * used));
      }
    }
    // Buy the ingredients together. Crafted salts have a separate estimated value.
    const full = settleDeal(0, purchase, buyHaggle);
    const half = settleDeal(0, purchase / 2, buyHaggle);
    const perBottle = (deal) => (salts - deal.net) / count;
    return { full: perBottle(full), half: perBottle(half), purchase: discountPrice ? half : full, count };
  }
  function initial() {
    return {
      effects: [{ id: 0, tier: 3, want: true }],
      items: [{ id: 25, qty: 1 }],
      difficulty: 1,
      popular: 1,
      trade: 0,
      sell: 0,
      promo: 0,
      demand: 0,
      soldYesterday: 0,
      talent: 0,
      bulk: 0,
      base: 0,
      discount: 0,
      saleOnly: false,
      sellHaggle: 0,
      buyHaggle: 0,
      target: "customer",
      extras: [],
    };
  }
  function calculate(data, state) {
    const { effects, items, difficulty, popular, trade, sell, promo, demand, soldYesterday, talent, bulk } = state;
    const points = sum(effects.map((e) => e.tier));
    const rated = effects.map((e) => {
      const relation = (extra) => data.compatibility[e.id][extra.id];
      const effective = Math.max(0, e.tier - sum(effects.filter((x) => relation(x) === 0).map((x) => x.tier)));
      const price = f(data.effects[e.id].price * f([0, 0.4, 0.7, 1][effective]));
      return { ...e, effective, price, extra: effects.filter((x) => relation(x) === 1).length };
    });
    const requested = rated.filter((e) => e.want);
    const accepted = requested.filter((e) => e.effective > 0);
    const herbs = items.filter((x) => x.id < 58 && x.qty > 0);
    const total = sum(herbs.map((x) => x.qty));
    const salt = sum(items.filter((x) => x.id >= 58).map((x) => x.qty));
    const maxTier = Math.max(0, ...requested.map((e) => e.tier));
    const extra = Math.max(0, ...accepted.map((e) => e.extra));
    const bonuses = state.extras.map(({ kind, value }) => {
      const qty = herbs.find((x) => x.id === value)?.qty || 0;
      switch (kind) {
        case "weak":
          return maxTier === 1 ? 3 : 1;
        case "strong":
          return maxTier === 3 ? 1.5 : 1;
        case "limit":
          return herbs.length <= value ? [1, 3, 2, 1.5][value] : 1;
        case "base":
          return state.base === value ? 2 : 1;
        case "avoidBase":
          return state.base !== value ? 1.5 : 1;
        case "include":
          return qty > 0 ? 1.5 : 1;
        case "exclude":
          return qty === 0 ? 1.5 : 1;
        case "main":
          return qty > 0 && qty * 2 >= total ? 2 : 1;
        case "dull":
          return salt === 0 ? 1.5 : 1;
        case "extra":
          return [1, 1.25, 1.5, 2.5, 5][extra];
        default:
          return 1;
      }
    });
    const greed = f(f(4 - f(trade / 10)) / f([1, 1, 0.4, 0.1][difficulty]));
    const saleFactor = f(1 / greed);
    const promotion = f(popularity(popular) + f(promo / 20));
    const seller = f(promotion + f(talent * f(0.01)));
    const multiplier = f(seller + f(f(demand / 100) * soldYesterday));
    const requests = bonuses.reduce((a, b) => f(a * b), 1);
    const base = (rows) => Math.floor(sum(rows.map((e) => e.price)));
    const customerBase = base(accepted);
    const merchantBase = base(rated);
    const customerPrice = f(f(customerBase * multiplier) * requests) * (difficulty === 0 ? 2 : 1);
    const merchantPrice = f(f(merchantBase * (1 + sell / 4)) * f(0.2));
    const customer = f(customerPrice * saleFactor);
    const merchant = f(merchantPrice * saleFactor);
    const sale = settleDeal(state.target === "merchant" ? merchant : customer, 0, state.sellHaggle);
    return {
      points,
      rated,
      bonuses,
      total,
      salt,
      ...(state.saleOnly ? {} : materialCost(items, data.items, bulk, greed, state.buyHaggle, state.discount)),
      customerBase,
      merchantBase,
      accepted: !!accepted.length,
      customer,
      merchant,
      sale,
    };
  }
  return { norm, matches, filterRequests, relation, haggleRates, settleDeal, initial, calculate };
})();
