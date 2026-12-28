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
  const sum = (arr) => arr.reduce((a, b) => a + b, 0);
  const up = (n) => Math.ceil(n - 1e-8);
  const down = (n) => Math.floor(n + 1e-8);
  function initial() {
    return {
      effects: [{ id: 0, tier: 3, want: true }],
      items: [{ id: 25, qty: 1 }],
      difficulty: 1,
      popular: 0,
      trade: 0,
      sell: 0,
      promo: 0,
      demand: 0,
      served: 0,
      talent: 0,
      bulk: 0,
      model: "tome",
      base: 0,
      discount: 0,
      target: "customer",
      extras: [],
    };
  }
  function calculate(data, state) {
    const { effects, items, difficulty, popular, trade, sell, promo, demand, served, talent, bulk } = state;
    const tome = state.model === "tome";
    const points = sum(effects.map((e) => e.tier));
    const rated = effects.map((e) => {
      const relation = (extra) => data.compatibility[e.id][extra.id];
      const effective = Math.max(0, e.tier - sum(effects.filter((x) => relation(x) === 0).map((x) => x.tier)));
      const price = data.effects[e.id].price * [0, 0.4, 0.7, 1][effective];
      return { ...e, effective, price, extra: effects.filter((x) => relation(x) === 1).length };
    });
    const requested = rated.filter((e) => e.want);
    const accepted = requested.filter((e) => e.effective > 0);
    const herbs = items.filter((x) => x.id < 58 && x.qty > 0);
    const total = sum(herbs.map((x) => x.qty));
    const salt = sum(items.filter((x) => x.id >= 58).map((x) => x.qty));
    const maxTier = Math.max(0, ...requested.map((e) => (tome ? e.effective : e.tier)));
    const extra = Math.max(0, ...accepted.map((e) => e.extra));
    const bonuses = state.extras.map(({ kind, value }) => {
      const qty = herbs.find((x) => x.id === value)?.qty || 0;
      switch (kind) {
        case "weak":
          return maxTier === 1 ? 3 : 1;
        case "strong":
          return maxTier === 3 ? 1.5 : 1;
        case "limit":
          return herbs.length && herbs.length <= value ? [1, 3, 2, 1.5][value] : 1;
        case "base":
          return state.base === value ? 2 : 1;
        case "avoidBase":
          return state.base !== value ? 1.5 : 1;
        case "include":
          return qty > 0 ? 1.5 : 1;
        case "exclude":
          return qty === 0 && tome ? 1.5 : 1;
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
    // V3.1 and the desktop app use different intermediate trading and popularity curves.
    const trading = tome ? 40 / (40 - trade) : 1 + trade * 0.05;
    const popularity =
      popular >= 15
        ? 1.6 + (popular - 15) / 100
        : popular === 1 && tome
          ? 1
          : [1, 1.1, 1.1, 1.1, 1.1, 1.2, 1.2, 1.3, 1.3, 1.3, 1.4, 1.4, 1.4, 1.5, 1.5][popular];
    const multiplier = trading * (popularity + promo * 0.05 + (talent + demand * served) / 100);
    const customer =
      sum(accepted.map((e) => e.price)) *
      0.25 *
      [2, 1, 0.4, 0.1][difficulty] *
      multiplier *
      bonuses.reduce((a, b) => a * b, 1);
    const merchant = sum(rated.map((e) => e.price)) * 0.05 * [1, 1, 0.4, 0.1][difficulty] * trading * (1 + sell * 0.25);
    // The cost columns use the sheet's five-bottle batch, rounded for each item.
    const factor = bulk ? (85 - 5 * bulk) / 100 : 1;
    const batch = (x) => up(x.qty * 5 * factor) / 5;
    const raw = sum(items.map((x) => batch(x) * data.items[x.id].price));
    const adjusted = raw * (1.5 - trading / 2) * [1, 1, 2.5, 10][difficulty];
    return {
      points,
      rated,
      bonuses,
      total,
      salt,
      raw,
      full: up(adjusted),
      half: up(adjusted / 2),
      accepted: !!accepted.length,
      customer: tome ? down(customer) : customer,
      merchant: tome ? (merchant < 10 ? down(merchant * 10) / 10 : down(merchant)) : merchant,
    };
  }
  return { norm, matches, filterRequests, initial, calculate };
})();
