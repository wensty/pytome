# pyTome on GitHub Pages

[Open the tools](https://wensty.github.io/pytome/). Choose English or 简体中文 in the header. Names and dialogue are taken from the community’s Alchemist’s Tome V3.1. The app runs entirely in the browser. Language and chapter checks use local storage.

The seven tools use the reviewed V3.1 tables in [data/](data/) and the shared PNG icons. Updating the recipe workbook, desktop prices or solver results leaves the published data unchanged. GitHub Pages builds without Git LFS or the desktop package.

Run these commands from the repository root with Python 3.10+ and Node 22.

```sh
python -m tools.build_site
python -m unittest discover -s tests -p test_web.py -v
node --test tests/site.test.cjs
```

To check the calculator, multi-effect filters, column stability and Chinese search aliases, use an installed copy of Google Chrome with Playwright Core.

```sh
npm install --no-save --no-package-lock --ignore-scripts playwright-core@1.66.1
node tests/site-browser.cjs
```

Open `build/site/index.html` locally. You can also serve the folder over HTTP. The Pages workflow builds a fresh directory on GitHub, tests the data and calculator, then publishes only that directory from main. Use **Actions → Publish pyTome Pages → Run workflow** to refresh manually.

| Link | Data and conventions |
| --- | --- |
| [Calculator](https://wensty.github.io/pytome/#profit) | Choose net profit or sale price only. Set the sale and ingredient purchase haggle levels independently. |
| [Compatibility](https://wensty.github.io/pytome/#compatibility) | Select several main effects to find additions compatible with every selected row. Filter by community category, name or relation. Select a result to look up its own row. |
| [Stock](https://wensty.github.io/pytome/#stock) | Source inventory IDs and base costs. Unlock conditions are maximum available chapter and closeness. |
| [Customers](https://wensty.github.io/pytome/#customers) | Combine dialogue keywords, accepted effects, storyline and karma. Select an effect to try it in the calculator. |
| [Elements](https://wensty.github.io/pytome/#elements) | All three views keep their column widths while filtering. Normal distance uses a strict threshold of 0.2 and short distance uses 0.07. Focus or hover a value for full precision. |
| [Merchant quests](https://wensty.github.io/pytome/#quests) | Repeated dialogue is collapsed. Distinct transcriptions remain available. |
| [Chapters](https://wensty.github.io/pytome/#path) | Progress is browser-local. Totals omit missing XP amounts. |

## Pricing reference

The calculator and the desktop app follow ordinary trades in Potion Craft Steam build 18969694. The rules were checked against the installed game’s potion review, trade and quest logic and its settings. The site runs without game files.

- Customers value requested effects. Merchants value all effects. Subtract conflicting tiers in the direction of each main effect. The remaining tiers I, II and III contribute 40%, 70% and 100% of their effect prices. Floor the sum once. Weak and strong requests use the highest original requested tier.
- Divide offers by the trading coefficient `(4 − Trading / 10) / difficulty factor`. The four difficulty factors are 1, 1, 0.4 and 0.1. Explorer also doubles customer prices. Merchants pay 20% before their sale talent and the trading coefficient.
- Customer popularity increases at levels 2, 5, 7, 10, 13 and 15. Enter paragon levels as 15 plus the paragon level. Promotion, talented seller and Great Demand add to the popularity multiplier. Great Demand counts potions sold yesterday.
- The game floors the net deal after subtracting purchases. Haggling adds an integer bonus calculated from the combined unrounded value of both sides. The calculator assumes a single potion sale outside the tutorial and a separate purchase of all ingredients. Both levels start at None. Each selected difficulty assumes its maximum gain and sufficient funds.
- Very easy, Easy, Medium, Hard and Very hard have nominal caps of 20%, 30%, 40%, 45% and 50%. For example, Fire II gives a base price of 171 and a Classic customer offer of 42.75 without other bonuses. A perfect Medium haggle adds 17 to the initial 42 for a payout of 59. Small deals may yield no bonus. The desktop API returns the offer from `calculate_profit` and settles trade totals with `settle_deal(sales, purchases, haggle=3)` for Medium.
- Apply the full or half shop price before haggling. Bulk brewing shares the purchase across five bottles and rounds each ingredient’s savings to the nearest unit, rounding ties down. Crafted salt values are estimates from the Tome and remain independent of shop discounts and haggling. Sale price only skips all costs while retaining ingredient and salt checks for extra requests.

## Updating reference data

Edit the relevant JSON table directly for small corrections. Keep the order of effects, items and elements stable. Other tables, icons and Chinese search aliases refer to them by index. Calculator prices come from `items.json` and `effects.json`, including the fixed salt estimates.

For a deliberate refresh from the full V3.1 workbook, install pyTome and fetch the LFS snapshot first. Run `python -m tools.export_site_data` to write a candidate set to `build/site-data/`. Compare it to `web/data/`, apply only the intended changes, and rerun the checks above. The exporter expects the V3.1 worksheet layout. No scheduled refresh or spreadsheet credentials are required.
