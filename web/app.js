"use strict";
const D = globalThis.TOME,
  A = globalThis.Alchemy;
const $ = (sel) => document.querySelector(sel);
const view = $("#view"),
  modal = $("#picker");
const esc = (v) =>
  String(v ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]
  );
const uniq = (xs) => [...new Set(xs)];
const fmt = (n) => Number(n.toFixed(4)).toLocaleString("en-US", { maximumFractionDigits: 4 });
const storage = {
  get(key, def) {
    try {
      return JSON.parse(localStorage.getItem("pytome-" + key)) ?? def;
    } catch {
      return def;
    }
  },
  set(key, val) {
    try {
      localStorage.setItem("pytome-" + key, JSON.stringify(val));
      return true;
    } catch {
      return false;
    }
  },
};
let en = storage.get("en", !navigator.language.toLowerCase().startsWith("zh"));
const t = (zh, eng) => (en ? eng : zh);
const zh =
  "治疗 中毒 冰霜 火 力量 疯长 法力 爆炸 灵巧 加速 石肤 睡眠 防毒 光 闪电 胶着 恶臭 减速 润滑 香气 酸 魅惑 防酸 防冻 防火 防电 狂怒 诅咒 透视 回春 恐忧 性欲 隐形 巨化 幻觉 缩小 悬浮 灵感 反魔法 幸运 死灵术".split(
    " "
  );
const alt = {
  0: "恢复 疗伤",
  3: "火焰",
  4: "强效",
  5: "生长 狂野生长",
  6: "魔力",
  9: "迅捷 迅敏",
  11: "沉睡",
  12: "毒素防护",
  13: "照明 光明",
  16: "臭味",
  18: "滑溜",
  19: "芬芳",
  20: "酸液 强酸",
  22: "强酸防护",
  23: "冰霜防护",
  24: "火焰防护",
  25: "闪电防护",
  28: "魔法视野",
  29: "青春 返老还童",
  30: "恐惧",
  31: "欲望 情欲",
  33: "变大",
  36: "飞行 漂浮",
  37: "启迪",
  40: "死灵法术",
};
const ez = "风 魔法 水 生命 土 死亡 火 爆炸".split(" ");
const salts = "虚无之盐 月之盐 日之盐 生命之盐 贤者之盐".split(" ");
const element = (el) => t(ez[D.elements.indexOf(el)], el.name);
const label = (id) => t(zh[id], D.effects[id].name);
const itemName = (id) => (id < 58 ? D.items[id].name : t(salts[id - 58], D.items[id].name));
const ep = (id) => [D.effects[id].name, zh[id], alt[id], D.effects[id].element].join(" ");
// Community categories keep their original names in both languages.
const byType = ["Harmful", "Swamp", "Universal", "Pheromone", "Buff", "Necro"].map((group) => ({
  group,
  ids: D.effects.flatMap((effect, i) => (effect.group === group ? [i] : [])),
}));
const grouped = (render) => byType.map(({ group, ids }) => render(group, ids)).join("");
const pic = (id, kind = "e") => `<img class="pic" src="icons/${kind}${id}.png" alt="" width="31" height="31">`;
const chip = (id) => `<span class="chip" title="${D.effects[id].name}">${pic(id)}${label(id)}</span>`;
const paths = {
  profit: "M8 3h8M9 3v7L4 18q-1 3 2 3h12q3 0 2-3l-5-8V3M7 14q3-1 5 0t5 0",
  compatibility: "M14 12a6 6 0 1 1-12 0 6 6 0 1 1 12 0m8 0a6 6 0 1 1-12 0 6 6 0 1 1 12 0",
  stock: "M3 10l2-6h14l2 6q-2 4-5 1-4 3-8 0-3 3-5-1M5 13v7h14v-7M10 20v-5h4v5",
  customers: "M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M4 21q0-7 8-7t8 7",
  elements: "M12 2l9 10-9 10-9-10zM12 2v20M3 12h18",
  quests: "M6 18V6q0-3 3-3h10a2 2 0 0 1 0 4h-2V3m0 4v11q0 3-3 3H5a2 2 0 0 1-2-3h11M9 9h5M9 13h4",
  path: "M3 4q5-1 9 2 4-3 9-2v15q-5-1-9 2-4-3-9-2zM12 6v15",
  search: "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0m-2 5 6 6",
  reset: "M4 4v6h6M4 10a8 8 0 1 1 1 7",
  plus: "M12 5v14M5 12h14",
  close: "m6 6 12 12M18 6 6 18",
  coin: "M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0m-9-5 3 5-3 5-3-5z",
  menu: "M3 5h18M3 12h18M3 19h18",
  next: "M4 12h16m-6-6 6 6-6 6",
};
const icon = (key) =>
  `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[key]}"/></svg>`;
const pages = {
  profit: [
    "利润计算器",
    "Profit calculator",
    "搭配药效与原料，比较向顾客和商人出售的收益。",
    "Compare customer and merchant returns for a custom potion.",
  ],
  compatibility: [
    "效果相容性",
    "Compatibility",
    "选择一个或多个主要效果，找出与它们都相容的附加效果。",
    "Choose one or more main effects to find additions compatible with all of them.",
  ],
  stock: [
    "商人图鉴",
    "Merchant stock",
    "按商人、到访时段与解锁条件查询商品。",
    "Browse stock by merchant, arrival time and unlock conditions.",
  ],
  customers: [
    "顾客需求",
    "Customer requests",
    "搜索台词、任务名或药效，查看顾客接受哪些药水。",
    "Find accepted effects by dialogue, quest name or potion effect.",
  ],
  elements: [
    "元素相性",
    "Elemental affinity",
    "对照八种元素，查看原料潜能和药效的主元素。",
    "Explore ingredient potential and the primary element of each effect.",
  ],
  quests: [
    "商人需求",
    "Merchant requests",
    "按商人或台词查找任务，核对可用的药效。",
    "Look up quests and desired effects by merchant or dialogue.",
  ],
  path: [
    "炼金术士之路",
    "The Alchemist's Path",
    "逐章记录主线进度。勾选状态只保存在当前浏览器。",
    "Track your progress by chapter. Checks stay in this browser.",
  ],
};
const routes = Object.keys(pages);
const title = (k) => t(...pages[k].slice(0, 2));
const p = A.initial(),
  checks = new Set(storage.get("checks", []));
const bases = () => (en ? ["Water", "Oil", "Wine"] : ["水", "油", "酒"]);
const filters = {
  customers: { group: "", karma: "", effects: [], query: "", page: 0 },
  quests: { group: "", effects: [], query: "", page: 0 },
  stock: { group: "", query: "", hour: "", chapter: "", closeness: "", page: 0 },
  elements: { mode: "normal", active: "", query: "" },
  compatibility: { mains: [0], query: "", group: "", relation: "" },
};
for (const r of [...D.customers, ...D.quests])
  r.search = [r.name, r.group, r.text, r.alternate, ...r.effects.map(ep)].join(" ");
let route,
  pick,
  chapter = "I";
const opt = (value, name, current) =>
  `<option value="${esc(value)}" ${String(current) === String(value) ? "selected" : ""}>${esc(name)}</option>`;
function select(name, entries, current, attribute = "data-f") {
  return `<select ${attribute}="${name}" aria-label="${name}">${entries.map((x) => (Array.isArray(x) ? opt(...x, current) : opt(x, x, current))).join("")}</select>`;
}
const field = (text, control) => `<label><small>${text}</small>${control}</label>`;
const tab = (action, value, txt, active) =>
  `<button data-act="${action}" data-id="${value}" aria-pressed="${!!active}" class="${active ? "on" : ""}">${txt}</button>`;
const button = (action, txt, id = "", cls = "") =>
  `<button class="${cls}" data-act="${action}" data-id="${id}">${txt}</button>`;
const xbutton = (action, id) =>
  `<button data-act="${action}" data-id="${id}" class="quiet" aria-label="${t("移除", "Remove")}">${icon("close")}</button>`;
const empty = () =>
  `<div class="empty">${t("没有匹配的记录，试试更少的筛选条件。", "No matches. Try fewer filters.")}</div>`;
const search = (hint, value = "", id = "search") =>
  `<label class="search">${icon("search")}<input type="search" id="${id}" aria-label="${hint}" placeholder="${hint}" value="${esc(value)}"></label>`;
function render() {
  route = location.hash.slice(1);
  if (!routes.includes(route)) route = "profit";
  document.documentElement.lang = en ? "en" : "zh-CN";
  document.title = title(route) + " · pyTome";
  $("#rail").innerHTML =
    `<a class="brand" href="#profit"><img src="mark.svg" alt="" width="58"><b>pyTome<small>POTION CRAFT</small></b></a>
 <nav>${routes.map((k, i) => (i === 0 || i === 2 ? `<h4>${i === 0 ? t("炼金工具", "Workbench") : t("大典索引", "Compendium")}</h4>` : "") + `<a href="#${k}" ${k === route ? 'aria-current="page"' : ""}>${icon(k)}${title(k)}</a>`).join("")}</nav>
 <div class="credit"><span class="orn">✧</span> Alchemist’s Tome <b>V3.1</b></div>`;
  $("#bar").innerHTML =
    `${button("menu", icon("menu") + " " + t("目录", "Menu"), "", "menu")}<span>${t("炼金术士大典", "Alchemist’s Tome")} <i> / </i> ${title(route)}</span>
 <div>${button("lang", en ? "简体中文" : "English", "", "lang")}<a class="github" href="https://github.com/wensty/pytome" target="_blank" rel="noopener">GitHub ↗</a></div>`;
  $("#kicker").innerHTML = "✦ &nbsp; " + pages[route][1].toUpperCase();
  $("h1").textContent = title(route);
  $("#summary").textContent = t(...pages[route].slice(2));
  $("footer").innerHTML =
    `<a href="https://docs.google.com/spreadsheets/d/1XJ1L_J14DpKjRfaQ3SSyUGeMF6oHzM5_FAyyqvbIPdA/" target="_blank" rel="noopener">Alchemist’s Tome V3.1 ↗</a> · MasterDisaster, Jee &amp; Potion Craft community<br>${t("社区资料快照 · 原始对白与物品名保留英文", "Community snapshot · Original English dialogue and item names")}`;
  if (route === "profit") profit();
  else if (route === "path") path();
  else browse();
}
function navigate() {
  modal.close();
  document.body.classList.remove("open");
  render();
  window.scrollTo(0, 0);
}
window.addEventListener("hashchange", navigate);
function showPicker(type) {
  pick = type;
  const effects = type !== "items";
  const multi = type === "compat";
  const heading = multi
    ? t("选择主要效果", "Choose main effects")
    : effects
      ? t("选择药效", "Choose an effect")
      : t("选择原料或盐", "Choose an ingredient or salt");
  modal.innerHTML = `<div class="line"><h2>${heading}</h2>${xbutton("close")}</div>
 ${search(t("搜索名称…", "Search by name…"), "", "find")}<div class="choices"></div>
 ${multi ? `<div class="line selection">${button("clearMains", t("清空选择", "Deselect all"), "", "quiet")}<strong id="selectedCount"></strong>${button("close", t("完成", "Done"))}</div>` : ""}`;
  modal.showModal();
  if (multi)
    modal.addEventListener(
      "close",
      () => {
        if (route === "compatibility") {
          browse();
          $('.tools [data-id="compat"]').focus({ preventScroll: true });
        }
      },
      { once: true }
    );
  $("#find").focus();
  choices();
}
function choices() {
  const items = pick === "items";
  if (pick === "compat") {
    $(".choices").innerHTML =
      grouped((group, ids) => {
        const choices = ids.filter((id) => A.matches(ep(id), $("#find").value));
        if (!choices.length) return "";
        return (
          `<strong>${group}</strong>` +
          choices.map((id) => tab("choose", id, chip(id), filters.compatibility.mains.includes(id))).join("")
        );
      }) || empty();
    $("#selectedCount").textContent = t("已选 ", "Selected ") + filters.compatibility.mains.length;
    return;
  }
  const used = pick === "filter" ? filters[route].effects : p[pick].map((x) => x.id);
  $(".choices").innerHTML =
    (items ? D.items : D.effects)
      .map((o, id) => {
        const name = items ? itemName(id) : label(id);
        if (!A.matches(items ? o.name + " " + name : ep(id), $("#find").value)) return "";
        const detail = name !== o.name ? o.name : items && p.saleOnly ? "" : fmt(o.price) + " G";
        return `<button data-act="choose" data-id="${id}" ${used.includes(id) ? "disabled" : ""}>${pic(id, items ? "i" : "e")}<span>${name}<small>${detail}</small></span></button>`;
      })
      .join("") || empty();
}
function toggleMain(id) {
  const f = filters.compatibility;
  f.mains = f.mains.includes(id) ? f.mains.filter((x) => x !== id) : [...f.mains, id];
  if (!f.mains.length) f.relation = "";
}
function choose(id) {
  if (pick === "compat") {
    toggleMain(id);
    choices();
    $(`.choices [data-id="${id}"]`).focus({ preventScroll: true });
    return;
  }
  if (pick === "filter") {
    filters[route].effects.push(id);
    filters[route].page = 0;
  } else if (pick === "items") p.items.push({ id, qty: 1 });
  else p.effects.push({ id, tier: 1, want: true });
  modal.close();
  route === "profit" ? profit() : browse();
}

function rows(effects) {
  const list = effects ? p.effects : p.items;
  return (
    list
      .map(
        ({ id, tier, want, qty }, index) => `<div class="row">
 ${pic(id, effects ? "e" : "i")}
 <div class="name">${effects ? label(id) : itemName(id)}<small>${effects ? D.effects[id].name : p.saleOnly ? "" : fmt(D.items[id].price) + " G / " + (id >= 58 ? t("粒", "grain") : t("份", "unit"))}</small></div>
 ${
   effects
     ? `<label class="want"><input type="checkbox" data-want="${index}" ${want ? "checked" : ""}>${t("需求", "Wanted")}</label><div class="levels">${[1, 2, 3].map((n) => tab("tier", index + ":" + n, "ⅠⅡⅢ"[n - 1], n === tier)).join("")}</div>`
     : `<div class="qty">${button("minus", "−", index)}<input type="number" aria-label="${esc(itemName(id))}" data-qty="${index}" min="0" max="999999" step="1" value="${qty}">${button("plus", "+", index)}</div>`
 }
 ${xbutton(effects ? "removeEffect" : "removeItem", index)}</div>`
      )
      .join("") ||
    `<p class="empty">${effects ? t("请选择药效", "Choose effects") : t("尚未添加原料", "No ingredients added.")}</p>`
  );
}
const extraTypes = () => ({
  weak: t("弱效", "Weak"),
  strong: t("强效", "Strong"),
  limit: t("原料种类上限", "Ingredient limit"),
  base: t("指定基底", "Use base"),
  avoidBase: t("排除基底", "Avoid base"),
  include: t("添加原料", "Include"),
  exclude: t("禁用原料", "Exclude"),
  main: t("主原料", "Main ingredient"),
  dull: t("无盐", "Salt-free"),
  extra: t("额外效果", "Extra effects"),
});
const groupOf = (kind) =>
  ["strong", "weak"].includes(kind) ? "tier" : ["base", "avoidBase"].includes(kind) ? "base" : kind;
function extras() {
  const types = extraTypes(),
    used = p.extras.map((x) => groupOf(x.kind));
  return (
    p.extras
      .map(({ kind, value }, i) => {
        let options =
          kind === "limit"
            ? [1, 2, 3]
            : ["include", "exclude", "main"].includes(kind)
              ? D.items.slice(0, 58).map((x, i) => [i, x.name])
              : groupOf(kind) === "base"
                ? bases().map((b, i) => [i, b])
                : [];
        return `<div class="extra">${types[kind]} ${options.length ? select(i, options, value, "data-value") : ""}<b id="bonus${i}"></b>${xbutton("delExtra", i)}</div>`;
      })
      .join("") +
    (p.extras.length < 4
      ? select(
          "extra",
          [
            ["", t("＋ 添加需求", "＋ Add request")],
            ...Object.entries(types).filter(([k]) => !used.includes(groupOf(k))),
          ],
          "",
          "data-add"
        )
      : "")
  );
}
function profit() {
  const wasOpen = $(".settings")?.open;
  const stat = (key, zh, en, max) =>
    field(t(zh, en), `<input data-stat="${key}" type="number" min="0" max="${max}" value="${p[key]}">`);
  const entries = (xs) => xs.map((x, i) => [i, x]);
  const levels = en
    ? ["None", "Very easy", "Easy", "Medium", "Hard", "Very hard"]
    : ["不议价", "非常简单", "简单", "中等", "困难", "非常困难"];
  const haggle = (key, title) =>
    field(
      title,
      select(
        key,
        A.haggleRates.map((rate, i) => [i, levels[i] + (rate ? ` · ${rate}%` : "")]),
        p[key],
        "data-p"
      )
    );
  const needItems =
    !p.saleOnly || p.extras.some(({ kind }) => ["limit", "include", "exclude", "main", "dull"].includes(kind));
  view.innerHTML = `<div class="columns"><div class="stack">
 <section class="box deal-options">
 <div class="tabs">${tab("saleOnly", 0, t("净利润", "Net profit"), !p.saleOnly)}${tab("saleOnly", 1, t("纯卖价预测", "Sale price only"), p.saleOnly)}</div>
 <div class="fields">${haggle("sellHaggle", t("卖出议价上限", "Max sale bonus"))}${p.saleOnly ? "" : haggle("buyHaggle", t("买入议价上限", "Max purchase discount"))}</div>
 </section>
 <section class="box">
 <div class="line"><h2>${icon("profit")}${t("药水配方", "Potion recipe")}</h2>${button("reset", icon("reset") + t("重置", "Reset"), "", "quiet")}</div>
 <div class="line sub"><b>${t("药效", "Effects")} <em id="points"></em></b>${select("base", entries(bases()), p.base, "data-p")}</div>
 ${rows(true)}
 ${button("add", icon("plus") + t("添加药效", "Add effect"), "effects", "add")}
 <p class="hint">${t("勾选顾客想要的效果。附加药效可能抵消需求等级。", "Check the effects requested by the customer. Incompatible additions reduce their tiers.")}</p>
 ${
   needItems
     ? `<div class="line sub"><b>${t("原料与盐", "Ingredients & salts")}</b><small id="counts"></small></div>
 ${p.saleOnly ? `<p class="hint">${t("仅用于判断顾客的额外需求。", "Used only to check extra requests.")}</p>` : ""}
 ${rows(false)}
 ${button("add", icon("plus") + t("添加原料或盐", "Add ingredient or salt"), "items", "add")}`
     : ""
 }
 </section>
 <section class="box"><div class="line"><h2>${icon("quests")}${t("顾客额外需求", "Extra requests")}</h2><small>${p.extras.length} / 4</small></div><div class="extras">${extras()}</div></section>
 </div><div class="stack">
 <section class="receipt" aria-live="polite" id="receipt"></section>
 <details class="box settings" ${wasOpen ? "open" : ""}><summary>${t("难度与天赋", "Difficulty & talents")}</summary>
 <div class="fields">
 ${field(t("游戏难度", "Difficulty"), select("difficulty", entries(["Explorer", "Classic", "Grandmaster", "Suffering"]), p.difficulty, "data-p"))}
 ${stat("popular", "人气等级", "Popularity", 1014)}${stat("trade", "交易天赋", "Trading", 20)}
 ${stat("sell", "向商人出售", "Merchant sales", 2)}${stat("promo", "药水推广", "Promotion", 5)}
 ${stat("demand", "药水需求", "Great demand", 2)}${stat("soldYesterday", "昨日售出药水数", "Potions sold yesterday", 99999)}
 ${stat("talent", "药水销售加成 %", "Talented seller %", 99999)}
 ${p.saleOnly ? "" : stat("bulk", "批量酿造", "Bulk brewing", 7)}</div>
 ${button("max", t("点满有上限的天赋", "Max capped talents"), "", "add")}</details>
 <details class="box"><summary>${t("计算说明", "Calculation notes")}</summary>
 <p class="note">${t("按游戏普通交易计算，不含教程保底。强弱需求看原始等级。基价按抵消后的等级合计并向下取整，再计算报价。人气 15 级后，每级巅峰请继续加 1。", "Standard trades exclude the tutorial minimum. Strength requests use original tiers. Base price sums effective tiers and rounds down before sale bonuses. Add each paragon level to popularity 15.")}</p>
 <p class="note">${t("议价按所选难度的最高收益预测，假设已解锁且双方金币充足。收益按取整前的交易总额计算，不足 1 金时可能没有收益。", "Haggling assumes the selected level is unlocked, a perfect result and enough gold. The bonus uses the unrounded trade total and can be zero on small trades.")}</p>
 <p class="note">${t("游戏对整笔交易的买卖差额向下取整。此处按单独卖一瓶、另行买齐原料计算。开启批量酿造后按五瓶分摊原料。盐按大典估价，不参与原料折扣。", "The game floors the net amount of the entire deal. This estimate sells one potion alone and buys ingredients separately in one purchase. Bulk brewing shares costs across five potions. Salts use fixed Tome estimates without shop discounts.")}</p></details></div></div>`;
  update();
}
function update() {
  const r = A.calculate(D, p);
  $("#points").textContent = r.points + " / 5";
  if ($("#counts"))
    $("#counts").textContent = fmt(r.total) + t(" 份 · ", " units · ") + fmt(r.salt) + t(" 粒盐", " grains");
  r.bonuses.forEach((b, i) => ($("#bonus" + i).textContent = "×" + b));
  const valid = r.points > 0 && r.points <= 5;
  const money = (n) => fmt(n) + " G";
  const offer = (n) => (Math.floor(+n.toFixed(4)) === Math.floor(n) ? money(n) : n.toPrecision(9) + " G");
  const customer = t("顾客", "Customer"),
    merchant = t("商人", "Merchant");
  const ok = valid && (p.target === "merchant" || r.accepted);
  const settlement = r.sale.net;
  const cost = p.saleOnly ? 0 : p.discount ? r.half : r.full;
  const value = settlement - cost;
  const cut = r.rated.filter((e) => e.tier > e.effective).map((e) => label(e.id) + " " + e.tier + " → " + e.effective);
  const line = (a, b, cls = "") => `<div class="line ${cls}"><span>${a}</span><strong>${b}</strong></div>`;
  const costDetails = p.saleOnly
    ? ""
    : `
 ${line(t("单瓶结算", "Single sale"), ok ? money(settlement) : "—")}
 ${p.buyHaggle ? line(t("每瓶购料节省", "Purchase savings per potion"), money(r.purchase.bonus / r.count)) : ""}
 ${line(t("每瓶成本估算", "Estimated unit cost"), money(cost))}
 ${line(t("结算 / 成本", "Sale / cost"), ok && cost ? fmt(settlement / cost) + " ×" : "—")}
 <div class="line cost"><span>${t("原料购价", "Purchase")}</span><div class="tabs">${tab("discount", 0, t("原价", "Full"), !p.discount)}${tab("discount", 1, t("半价", "Half"), p.discount)}</div></div>`;
  $("#receipt").innerHTML =
    `<div class="line"><h2>${icon("coin")}${p.saleOnly ? t("卖价预测", "Sale estimate") : t("收益估算", "Profit estimate")}</h2><small>${p.sellHaggle ? t("卖出议价 ", "Sale bonus ") + A.haggleRates[p.sellHaggle] + "%" : t("卖出未议价", "No sale bonus")}</small></div>
 <div class="tabs">${tab("target", "customer", customer, p.target === "customer")}${tab("target", "merchant", merchant, p.target === "merchant")}</div>
 <div class="payout"><small>${p.saleOnly ? t("单瓶到手价", "Gold per potion") : t("每瓶净利润", "Net profit per potion")}</small><strong>${ok ? (!p.saleOnly && value > 0 ? "+" : "") + fmt(value) : "—"} <i>G</i></strong></div>
 ${!valid ? `<p class="warning">${t("药效总等级须为 1 至 5。", "Use 1–5 effect points.")}</p>` : !ok ? `<p class="warning">${t("没有生效的需求药效，顾客不会接受。", "No requested effect remains active.")}</p>` : ""}
 ${cut.length ? `<p class="warning">${cut.join(" · ")}</p>` : ""}
 ${line(t("药水基价", "Base price"), ok ? money(r[p.target + "Base"]) : "—")}
 ${line(t("顾客报价", "Customer offer"), valid && r.accepted ? offer(r.customer) : "—")}
 ${line(t("商人报价", "Merchant offer"), valid ? offer(r.merchant) : "—")}
 ${p.sellHaggle ? line(t("议价前结算", "Before haggling"), ok ? money(r.sale.before) : "—") : ""}
 ${p.sellHaggle ? line(t("卖出议价收益", "Sale bonus"), ok ? "+" + money(r.sale.bonus) : "—") : ""}
 ${costDetails}`;
}

const all = (zh, en, arr) => [["", t(zh, en)], ...arr];
const vendors = uniq(D.stock.map((r) => r.vendor));
const timeNames = { Dusk: "黄昏", Noon: "正午", Dawn: "清晨" };
function browse() {
  const f = filters[route],
    quests = route === "quests";
  let html = "",
    hint = t("搜索台词、任务名、药效…", "Search dialogue, quest name or effect…");
  if (quests || route === "customers") {
    html = select(
      "group",
      all(
        quests ? "所有商人" : "所有剧情",
        quests ? "All merchants" : "All storylines",
        uniq(D[route].map((x) => x.group).filter(Boolean)).sort()
      ),
      f.group
    );
    if (!quests)
      html += select(
        "karma",
        all("全部声望", "All karma", [
          ["+", t("声望 ≥ 0", "Karma ≥ 0")],
          ["-", t("声望 ≤ 0", "Karma ≤ 0")],
          ["0", t("声望 = 0", "Karma = 0")],
        ]),
        f.karma
      );
    html += button("add", icon("plus") + t("药效", "Effect"), "filter");
  } else if (route === "stock") {
    hint = t("搜索商品或商人…", "Search items or vendors…");
    html =
      select("group", all("所有商人", "All merchants", vendors), f.group) +
      select(
        "hour",
        all(
          "所有时段",
          "Any time",
          Object.keys(timeNames).map((k) => [k, t(timeNames[k], k)])
        ),
        f.hour
      ) +
      select(
        "chapter",
        all(
          "所有章节",
          "All chapters",
          Array.from({ length: 10 }, (_, i) => [i + 1, t("第 " + (i + 1) + " 章", "Chapter " + (i + 1))])
        ),
        f.chapter
      ) +
      select(
        "closeness",
        all(
          "所有好感",
          "Any closeness",
          uniq(D.stock.map((r) => r.closeness))
            .sort((a, b) => a - b)
            .map((n) => [n, t("好感 ", "Closeness ") + n])
        ),
        f.closeness
      );
  } else if (route === "elements") {
    html = select(
      "active",
      all(
        "所有元素",
        "All elements",
        D.elements.map((el, i) => [i, element(el)])
      ),
      f.active
    );
    hint = t("搜索原料或药效…", "Search ingredients or effects…");
  } else {
    hint = t("搜索附加效果…", "Find additional effects…");
    html = select(
      "group",
      all(
        "全部类型",
        "All types",
        byType.filter(({ group }) => group !== "Necro").map(({ group }) => group)
      ),
      f.group
    );
    if (f.mains.length)
      html += select(
        "relation",
        [
          ["", t("所有关系", "All relations")],
          ["1", t("相容", "Compatible")],
          ["0", t("冲突", "Incompatible")],
        ],
        f.relation
      );
  }
  const top =
    route === "elements"
      ? `<div class="tabs">${tab("mode", "normal", t("常规距离", "Normal distance"), f.mode === "normal")}${tab("mode", "short", t("短距离", "Short distance"), f.mode === "short")}${tab("mode", "effect", t("效果元素分类", "Effect elements"), f.mode === "effect")}</div>`
      : route === "compatibility"
        ? `<div class="line focus"><strong>${t("主要效果", "Main effects")}</strong>${f.mains.map((i) => button("toggleMain", chip(i) + " ×", i)).join("")}${button("add", icon("plus") + t("选择效果", "Choose effects"), "compat")}</div>`
        : "";
  view.innerHTML = `<div class="box tools">${top}<div class="filters">${search(hint, f.query)}${html}${button("clear", icon("reset") + t("清除", "Clear"), "", "quiet")}</div>
 ${f.effects?.length ? `<div class="chips">${t("同时包含", "Contains all")} ${f.effects.map((id) => button("pop", chip(id) + " ×", id)).join("")}</div>` : ""}</div><div id="results"></div>`;
  results();
}
function paged(data, renderRows) {
  const f = filters[route],
    size = 20;
  const last = Math.max(0, Math.ceil(data.length / size) - 1);
  f.page = Math.min(f.page, last);
  const nav = `<div class="pagination"><button data-act="page" data-id="-1" ${!f.page ? "disabled" : ""}>‹</button>${f.page + 1} / ${last + 1}<button data-act="page" data-id="1" ${f.page === last ? "disabled" : ""}>›</button></div>`;
  return (
    `<div class="line resultline"><strong>${data.length} ${t("条记录", "records")}</strong>${nav}</div>` +
    (data.length ? renderRows(data.slice(f.page * size, (f.page + 1) * size)) + (last ? nav : "") : empty())
  );
}
function requests(f) {
  const merchant = route === "quests";
  return paged(A.filterRequests(D[route], f), (list) =>
    list
      .map((r) => {
        const meta = merchant ? r.group + " · " + r.number : r.name;
        const karma = r.karma == null ? t("未记录", "Unknown") : r.karma > 0 ? "+" + r.karma : r.karma;
        return `<article class="request box"><div class="line"><strong>${esc(meta)}</strong>${merchant ? `<small>${esc(r.name)}</small>` : `<span class="badge ${r.karma < 0 ? "red" : ""}">${t("声望", "Karma")} ${karma}</span>`}</div>
 <p>${esc(r.text || t("原表未记录对白", "Dialogue not recorded"))}</p>
 ${r.alternate ? `<details><summary>${t("另一版对白", "Alternate text")}</summary><p>${esc(r.alternate)}</p></details>` : ""}
 <div class="chips">${r.effects.map((id) => button("use", chip(id) + " ↗", id)).join("")}</div></article>`;
      })
      .join("")
  );
}
const table = (head, body, cls = "") =>
  body
    ? `<div class="table ${cls}" tabindex="0"><table><thead><tr>${head.map((h) => `<th>${h}</th>`).join("")}</tr></thead><tbody>${body}</tbody></table></div>`
    : empty();
function stock(f) {
  const data = D.stock.filter(
    (r) =>
      (!f.group || f.group === r.vendor) &&
      (!f.hour || f.hour === r.hour) &&
      (!f.chapter || r.chapter <= +f.chapter) &&
      (!f.closeness || r.closeness <= +f.closeness) &&
      A.matches([r.vendor, r.item, r.label, D.items[r.ingredient]?.name].join(" "), f.query)
  );
  const note = t(
    "按已到达章节和当前好感筛选。基价沿用商人表单位，原料为主页标价的 10 倍。",
    "Shows unlocked stock. Base costs use the merchant sheet scale, 10× the home price for ingredients."
  );
  return (
    `<p class="note">${note}</p>` +
    paged(data, (list) =>
      table(
        [
          t("商品", "Item"),
          t("商人", "Merchant"),
          t("好感", "Closeness"),
          t("章节", "Chapter"),
          t("基价", "Base cost"),
        ],
        list
          .map(
            (r) =>
              `<tr><td><div class="chip">${r.ingredient == null ? "" : pic(r.ingredient, "i")}<span>${esc(r.label || r.item)}${r.label ? `<small>${esc(r.item)}</small>` : ""}</span></div></td><td>${esc(r.vendor)}<small>${t(timeNames[r.hour], r.hour)}</small></td><td>${r.closeness}</td><td>${r.chapter}</td><td>${fmt(r.price)}</td></tr>`
          )
          .join("")
      )
    )
  );
}
function compatibility(f) {
  const ids = byType.flatMap(({ ids }) => ids);
  const relations = D.effects.map((_, i) => A.relation(D.compatibility, f.mains, i));
  const cols = ids.filter(
    (i) =>
      (!f.group || f.group === D.effects[i].group) &&
      A.matches(ep(i), f.query) &&
      (f.relation === "" || +f.relation === relations[i])
  );
  const groups = !f.mains.length
    ? ""
    : [1, 0]
        .map((mode) => {
          if (f.relation !== "" && +f.relation !== mode) return "";
          const filtered = cols.filter((i) => relations[i] === mode);
          const heading = mode ? t("全部相容", "Compatible with all") : t("至少一项冲突", "Conflicts with one or more");
          const chips = grouped((group, members) => {
            const matches = members.filter((i) => filtered.includes(i));
            if (!matches.length) return "";
            return `<div class="effect-type"><strong>${group === "Necro" ? "" : group}</strong><div class="chips">${matches.map((i) => button("request", chip(i), i, mode ? "" : "bad")).join("")}</div></div>`;
          });
          return `<section class="box group" data-relation="${mode}"><h2>${heading} <em>${filtered.length}</em></h2>${chips || empty()}</section>`;
        })
        .join("");
  const matrix = table(
    [
      t("主要 ↓  附加 →", "Main ↓  Add →"),
      ...cols.map(
        (j) =>
          `<span class="${relations[j] === 1 ? "match" : ""}" title="${label(j)}" aria-label="${label(j)}">${pic(j)}</span>`
      ),
    ],
    cols.length
      ? ids
          .map(
            (i) =>
              `<tr class="${f.mains.includes(i) ? "active" : ""}"><th>${tab("toggleMain", i, chip(i), f.mains.includes(i))}</th>${cols
                .map((j) => {
                  const v = D.compatibility[i][j];
                  return `<td title="${label(i)} → ${label(j)}" class="v${v}">${v === 1 ? "✓" : v === 0 ? "×" : "·"}</td>`;
                })
                .join("")}</tr>`
          )
          .join("")
      : "",
    "matrix"
  );
  return `<p class="note">${t("相容性有方向。点击结果可单独反查该效果，点击表格行名可增删主要效果。", "Direction matters. Select a result to look it up on its own, or toggle main effects using the row labels.")}</p>${groups}<h2>${t("相容性全表", "Compatibility matrix")}</h2>${matrix}`;
}
function elements(f) {
  const effect = f.mode === "effect",
    normal = f.mode === "normal",
    threshold = normal ? 0.2 : 0.07,
    idx = f.active === "" ? null : +f.active;
  const head = [
    effect ? t("药效", "Effect") : t("原料", "Ingredient"),
    ...(effect ? [t("主元素", "Primary")] : []),
    ...D.elements.map(
      (el, i) =>
        `<button class="el" style="background:${el.color}" data-act="element" data-id="${i}">${element(el)}${idx === i ? " ↓" : ""}</button>`
    ),
  ];
  const note = effect
    ? t(
        "按主元素分类。选择元素查看对应药效，数值为各元素潜能。",
        "Grouped by primary element. Select an element to filter effects. Numbers show potential."
      )
    : normal
      ? t(
          "主原料和禁用原料的候选条件为潜能大于 0.2。选择列头筛选并排序。",
          "Main or forbidden ingredient candidates require potential > 0.2. Click a column to filter and sort."
        )
      : t("指定添加一种原料时，候选条件为潜能大于 0.07。", "An added ingredient requires potential > 0.07.");
  const list = (effect ? D.effects : D.items.slice(0, 58))
    .map((o, id) => ({ o, id, values: effect ? o.weights : o[f.mode] }))
    .filter(
      ({ o, id, values }) =>
        A.matches(effect ? ep(id) : o.name, f.query) &&
        (idx === null || (effect ? o.element === D.elements[idx].name : values[idx] > threshold))
    );
  if (idx !== null) list.sort((a, b) => b.values[idx] - a.values[idx]);
  else if (effect) list.sort((a, b) => a.o.element.localeCompare(b.o.element));
  return (
    `<p class="note">${note} · ${list.length} / ${effect ? 41 : 58}</p>` +
    table(
      head,
      list
        .map(({ o, id, values }) => {
          const main = D.elements.find((el) => el.name === o.element);
          return `<tr><th>${effect ? chip(id) : `<span class="chip">${pic(id, "i")}${o.name}</span>`}</th>
 ${effect ? `<td style="background:${main.color}">${element(main)}</td>` : ""}${values
   .map((v, k) => {
     const el = D.elements[k];
     const color = el.color + ((effect ? el === main : v > threshold) ? "cd" : "24");
     return `<td tabindex="0" aria-label="${element(el)} ${v}" style="background:${color}"><span class="potential"><span>${v.toFixed(4)}</span><small>${v}</small></span></td>`;
   })
   .join("")}</tr>`;
        })
        .join("") || `<tr><td colspan="${head.length}">${empty()}</td></tr>`,
      "affinity " + f.mode
    )
  );
}
function results() {
  const f = filters[route];
  const left = $(".affinity")?.scrollLeft;
  $("#results").innerHTML = { stock, elements, quests: requests, customers: requests, compatibility }[route](f);
  if (left && route === "elements") $(".affinity").scrollLeft = left;
}
function path() {
  const tabs = Object.keys(D.chapters)
    .map((k) => tab("chapter", k, k, chapter))
    .join("");
  const tasks = D.chapters[chapter],
    total = Object.values(D.chapters).flat().length;
  const xp = tasks.reduce((a, [, n]) => a + (n || 0), 0);
  const ids = tasks.map((_, i) => chapter + "-" + i);
  view.innerHTML = `<section class="box"><div class="line"><h2>${t("主线进度", "Progress")} <em id="done"></em></h2><progress id="progress" max="${total}"></progress></div>
 <div class="tabs chapters">${tabs}</div>
 <div class="line sub"><h2>${t("第 " + chapter + " 章", "Chapter " + chapter)}</h2><small>${t("已知经验", "Known XP")} · ${fmt(xp)} XP</small></div>
 ${tasks.map(([text, n], i) => `<label class="task"><input data-task="${ids[i]}" type="checkbox" ${checks.has(ids[i]) ? "checked" : ""}><span>${esc(text)}</span><b>${n == null ? t("未记录", "Unknown") : fmt(n) + " XP"}</b></label>`).join("")}<small id="save"></small></section>`;
  countDone();
}
function countDone() {
  $("#done").textContent = checks.size + " / " + $("#progress").max;
  $("#progress").value = checks.size;
}

document.addEventListener("click", (event) => {
  const el = event.target.closest("button");
  if (event.target.closest("nav a, .brand")) document.body.classList.remove("open");
  if (!el) return;
  const { act, id } = el.dataset,
    n = +id,
    f = filters[route];
  switch (act) {
    case "lang":
      en = !en;
      storage.set("en", en);
      render();
      break;
    case "menu":
      document.body.classList.toggle("open");
      break;
    case "add":
      showPicker(id);
      break;
    case "choose":
      choose(n);
      break;
    case "close":
      modal.close();
      break;
    case "tier": {
      const [i, tier] = id.split(":");
      p.effects[i].tier = +tier;
      profit();
      break;
    }
    case "reset":
      Object.assign(p, A.initial());
      profit();
      break;
    case "max":
      Object.assign(p, { sell: 2, promo: 5, demand: 2, trade: 20, bulk: 7 });
      profit();
      break;
    case "removeEffect":
      p.effects.splice(n, 1);
      profit();
      break;
    case "removeItem":
      p.items.splice(n, 1);
      profit();
      break;
    case "plus":
    case "minus":
      p.items[n].qty = Math.max(0, Math.min(999999, p.items[n].qty + (act === "plus" ? 1 : -1)));
      profit();
      break;
    case "saleOnly":
      p.saleOnly = Boolean(n);
      profit();
      break;
    case "target":
      p.target = id;
      update();
      break;
    case "discount":
      p.discount = n;
      update();
      break;
    case "delExtra":
      p.extras.splice(n, 1);
      profit();
      break;
    case "pop":
      f.effects = f.effects.filter((x) => x !== n);
      f.page = 0;
      browse();
      break;
    case "clear":
      if (route === "compatibility") f.mains = [];
      Object.assign(f, {
        group: "",
        query: "",
        effects: [],
        karma: "",
        page: 0,
        hour: "",
        chapter: "",
        closeness: "",
        relation: "",
        active: "",
      });
      browse();
      break;
    case "clearMains":
      f.mains = [];
      f.relation = "";
      choices();
      break;
    case "toggleMain": {
      const table = el.closest(".matrix");
      const position = table && [table.scrollLeft, table.scrollTop, table.getBoundingClientRect().top];
      toggleMain(n);
      browse();
      if (position && $(".matrix")) {
        $(".matrix").scrollTo(position[0], position[1]);
        window.scrollBy(0, $(".matrix").getBoundingClientRect().top - position[2]);
        $(`.matrix [data-id="${n}"]`).focus({ preventScroll: true });
      }
      break;
    }
    case "request":
      f.mains = [n];
      f.group = "";
      f.query = "";
      f.relation = "";
      browse();
      view.scrollIntoView();
      break;
    case "element":
      f.active = f.active === id ? "" : id;
      $('[data-f="active"]').value = f.active;
      results();
      $(`.affinity [data-id="${id}"]`).focus({ preventScroll: true });
      break;
    case "mode":
      f.mode = id;
      f.query = "";
      browse();
      break;
    case "page":
      f.page += n;
      results();
      view.scrollIntoView();
      break;
    case "chapter":
      chapter = id;
      path();
      break;
    case "use":
      p.effects = [{ id: n, tier: 3, want: true }];
      p.items = [];
      p.extras = [];
      p.target = "customer";
      location.hash = "profit";
      break;
  }
});
document.addEventListener("input", (event) => {
  const el = event.target,
    d = el.dataset;
  if (el.id === "find") choices();
  if (el.id === "search") {
    filters[route].query = el.value;
    filters[route].page = 0;
    results();
  }
  if (el.type === "number") {
    const value = Math.min(+el.max, Math.max(0, Math.floor(+el.value)));
    if (el.value !== "") el.value = value;
    if (d.stat) p[d.stat] = value;
    if (d.qty != null) p.items[d.qty].qty = value;
    update();
  }
});
document.addEventListener("change", (event) => {
  const el = event.target,
    d = el.dataset,
    v = el.value;
  if (el.type === "number" && v === "") el.value = "0";
  if (d.f) {
    const f = filters[route];
    f[d.f] = v;
    f.page = 0;
    results();
  }
  if (d.p) {
    p[d.p] = +v;
    update();
  }
  if (d.want != null) {
    p.effects[d.want].want = el.checked;
    update();
  }
  if (d.add && v) {
    p.extras.push({ kind: v, value: v === "limit" ? 1 : 0 });
    profit();
  }
  if (d.value != null) {
    p.extras[d.value].value = +v;
    update();
  }
  if (d.task) {
    if (el.checked) checks.add(d.task);
    else checks.delete(d.task);
    if (!storage.set("checks", [...checks]))
      $("#save").textContent = t("浏览器不允许保存进度", "Browser storage unavailable");
    countDone();
  }
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") document.body.classList.remove("open");
});
render();
