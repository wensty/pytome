"""Compute a read-only preview of the community Tome from the bundled snapshot."""

import argparse
import json
from importlib.metadata import version
from math import isclose, isfinite
from pathlib import Path
from time import perf_counter

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .common import ASSET_DATA_DIR, BATCH_PRODUCTION_COST_RATE, BATCH_PRODUCTION_RATE, SALT_MASTERY_MULT
from .effects import Effects, PotionBases
from .ingredients import Ingredients, Salts
from .read_tome_recipes import read_tome_recipes
from .recipe_metrics import scaled_per_product_unit
from .recipes import Recipe, infer_dull_lowlander_recipes
from .salty_skirt_optimizer import SaltySkirtReport, solve_salt_recipes


def ingredient_prices(path: Path) -> tuple[float, ...]:
    """Main Page order matches Ingredients, with Rainbow Cap and Fable Bismuth last."""
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = list(book["Main Page"].iter_rows(max_row=4, max_col=32, values_only=True))
        prices = (*rows[1][4:32], *rows[3][4:32], rows[3][0], rows[3][2])
        for item in Ingredients:
            price = prices[item]
            if type(price) not in (int, float) or not isfinite(price) or price <= 0:
                raise ValueError(f"Invalid Main Page price for {item.ingredient_name}")
        return prices
    finally:
        book.close()


def checked_rates(report: SaltySkirtReport) -> tuple[float, ...]:
    """Cross-check LP mixing cost against the inputs consumed in each rounded order."""
    rates = tuple(report.per_salt_optima[s].ingredient_cost_per_unit for s in Salts)
    for salt in Salts:
        order = report.order_vectors[salt]
        if not order.choices or order.produced_units <= 0 or not isfinite(rates[salt]) or rates[salt] <= 0:
            raise ValueError(f"Incomplete {report.objective} result for {salt.name}")
        consumed = order.ingredient_cost + sum(q * rates[s] for s, q in enumerate(order.salt_consumption))
        if not isclose(rates[salt] * order.produced_units, consumed, rel_tol=1e-7, abs_tol=1e-6):
            raise ValueError(f"Unbalanced {report.objective} order for {salt.name}")
    return rates


def _effects(tiers):
    return " · ".join(f"{e.effect_name} {tiers[e]}" for e in Effects if tiers[e])


def _amounts(herbs, salts):
    parts = [f"{i.ingredient_name} × {herbs[i]}" for i in Ingredients if herbs[i]]
    parts.extend(f"{s.salt_name} × {salts[s]}" for s in Salts if salts[s])
    return " + ".join(parts)


def recipe_totals(recipe: Recipe, prices, gold, materials, scale: str):
    herbs = [scaled_per_product_unit(n, production_scale=scale) for n in recipe.ingredient_num_list]
    salts = [scaled_per_product_unit(n, production_scale=scale) for n in recipe.salt_grain_list]
    return (
        sum(herbs[i] * prices[i] for i in Ingredients) + sum(salts[s] * gold[s] for s in Salts),
        sum(herbs) + sum(salts[s] * materials[s] for s in Salts),
    )


def _table(book, name, headers, widths, rows, formats=None):
    sheet = book.create_sheet(name)
    sheet.sheet_view.showGridLines = False
    sheet.sheet_properties.tabColor = "915836"
    sheet.freeze_panes = "B2"
    sheet.append(headers)
    sheet.row_dimensions[1].height = 26
    for col, width in enumerate(widths, 1):
        sheet.column_dimensions[get_column_letter(col)].width = width
    for row in rows:
        sheet.append(row)
    if sheet.max_row == 1:
        raise ValueError(f"Empty preview sheet: {name}")
    sheet.auto_filter.ref = sheet.dimensions
    head = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    fills = [PatternFill("solid", fgColor=color) for color in ("6A3E2D", "F5E8CF", "FCF6E9")]
    warning = PatternFill("solid", fgColor="FFCA82")
    align = Alignment(vertical="center", wrap_text=True)
    for number, cells in enumerate(sheet.rows, 1):
        for cell in cells:
            cell.alignment = align
            cell.fill = fills[0 if number == 1 else 1 + number % 2]
            if number == 1:
                cell.font = head
            elif cell.value == PotionBases.Unknown.base_name:
                cell.fill = warning
            elif formats and cell.column in formats:
                cell.number_format = formats[cell.column]


def build_preview(recipes, prices, price_report, material_report):
    gold, materials = checked_rates(price_report), checked_rates(material_report)
    lowlander = infer_dull_lowlander_recipes(recipes)
    book = Workbook()
    book.remove(book.active)
    _table(book, "盐价", ("盐", "金币 / 粒", "素材 / 粒", "每批产量（粒）"), (26, 20, 20, 22),
           ((s.salt_name, gold[s], materials[s], price_report.order_vectors[s].produced_units) for s in Salts),
           {2: "0.00000000", 3: "0.00000000"})
    _table(book, "配方成本", ("效果与等级", "基底", "单瓶金币", "单瓶素材", "批量金币 / 瓶", "批量素材 / 瓶", "单瓶用料"),
           (48, 14, 16, 16, 18, 18, 72),
           ((_effects(r.effect_tier_list), r.base.base_name,
             *recipe_totals(r, prices, gold, materials, "single"),
             *recipe_totals(r, prices, gold, materials, "batch"),
             _amounts(r.ingredient_num_list, r.salt_grain_list)) for r in recipes),
           {i: "0.000000" for i in range(3, 7)})
    _table(book, "无盐单材", ("地图", "效果", "等级", "原料", "数量", "完整效果"),
           (14, 30, 10, 28, 10, 54),
           ((base.base_name, effect.effect_name, r.effect_tier_list[effect], item.ingredient_name,
             r.ingredient_num_list[item], _effects(r.effect_tier_list))
            for (base, effect, item), r in sorted(lowlander.items())))
    orders = [(label, report.order_vectors[s]) for label, report in
              (("金币最少", price_report), ("素材最少", material_report)) for s in Salts]
    _table(book, "炼盐订单", ("目标", "盐", "每批产量", "药剂数", "批量取整后总用料"),
           (16, 26, 14, 12, 102),
           ((label, v.target_salt.salt_name, v.produced_units, len(v.choices),
             _amounts(v.ingredient_consumption, v.salt_consumption)) for label, v in orders))
    _table(book, "炼盐选方", ("目标", "盐", "组件", "序号", "要求", "实际效果", "基底", "单瓶用料"),
           (16, 26, 24, 10, 48, 48, 14, 72),
           ((label, v.target_salt.salt_name, c.component_group, idx, _effects(c.potion_signature),
             _effects(c.recipe.effect_tier_list), c.recipe.base.base_name,
             _amounts(c.recipe.ingredient_num_list, c.recipe.salt_grain_list))
            for label, v in orders for idx, c in enumerate(v.choices, 1)))
    return book


def generate(output: Path):
    path = ASSET_DATA_DIR / "tome.xlsx"
    prices = ingredient_prices(path)
    source, _, _ = read_tome_recipes(path)
    # Sorting also stabilizes the order of interchangeable MILP candidates.
    recipes = sorted((r for r in source if not r.hidden),
                     key=lambda r: (_effects(r.effect_tier_list), r.base,
                                    tuple(r.ingredient_num_list), tuple(r.salt_grain_list)))
    if any(not r.is_valid or not any(r.effect_tier_list) or not any(r.ingredient_num_list)
           or min(*r.ingredient_num_list, *r.salt_grain_list) < 0 for r in recipes):
        raise ValueError("Invalid effect or ingredient amounts in the snapshot")
    runs = {}
    reports = []
    for weights in (prices, None):
        start = perf_counter()
        report = solve_salt_recipes(recipes, ingredient_prices=weights)
        reports.append(report)
        runs[report.objective] = {
            "iterations": report.iteration_count,
            "seconds": round(perf_counter() - start, 3),
            "per_grain": {s.name: report.per_salt_optima[s].ingredient_cost_per_unit for s in Salts},
        }
    book = build_preview(recipes, prices, *reports)
    counts = {ws.title: ws.max_row - 1 for ws in book}
    unknown = sum(r.base == PotionBases.Unknown for r in recipes)
    review = [
        f"{label} · {salt} · #{idx} · {effects}"
        for label, salt, _, idx, _, effects, base, _ in book["炼盐选方"].iter_rows(min_row=2, values_only=True)
        if base == PotionBases.Unknown.base_name
    ]
    solver = f"PySCIPOpt {version('pyscipopt')}"
    summary = [
        "## 大典快照试算", "",
        f"可用配方 {len(recipes)} 条，隐藏 {len(source) - len(recipes)} 条。投稿未参与计算，未写入 Google 表格。",
        f"无盐单材 {counts['无盐单材']} 条。{unknown} 条配方的基底未知，保留参与炼盐，排除在单材表外。",
        f"批量酿造 {BATCH_PRODUCTION_RATE} 瓶，用料系数 {BATCH_PRODUCTION_COST_RATE}，盐产量倍率 {SALT_MASTERY_MULT}。",
        f"求解环境为 {solver}。多套方案并列最优时，不同环境可能选用不同配方。",
        "", "| 盐 | 金币 / 粒 | 素材 / 粒 |", "| --- | ---: | ---: |",
        *(f"| {s.salt_name} | {runs['price']['per_grain'][s.name]:.8f} | "
          f"{runs['materials']['per_grain'][s.name]:.8f} |" for s in Salts),
        "",
        *(f"- {name} 求解 {run['iterations']} 轮，耗时 {run['seconds']:.3f} 秒。" for name, run in runs.items()),
    ]
    if review:
        summary.extend(["", "### 选方中待核对的基底", "", *(f"- {item}" for item in review)])
    result = json.dumps({"solver": solver, "rows": counts, "unknown_base": unknown, "review": review, "runs": runs},
                        ensure_ascii=False, allow_nan=False, indent=2)
    output.mkdir(parents=True, exist_ok=True)
    book.save(output / "tome-preview.xlsx")
    (output / "report.json").write_text(result + "\n", encoding="utf-8")
    (output / "summary.md").write_text("\n".join(summary) + "\n", encoding="utf-8")
    print(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path("build/preview"))
    generate(parser.parse_args().output)
