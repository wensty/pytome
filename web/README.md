# pyTome on GitHub Pages

[Open the tools](https://wensty.github.io/pytome/). Choose English or 简体中文 in the header. Names and dialogue are taken from the community’s Alchemist’s Tome V3.1. The app runs entirely in the browser. Language and chapter checks use local storage.

The seven tools use the reviewed V3.1 tables in [data/](data/) and the shared PNG icons. Updating the recipe workbook, desktop prices or solver results leaves the published data unchanged. GitHub Pages builds without Git LFS or the desktop package.

Run these commands from the repository root with Python 3.10+ and Node 22.

```sh
python -m tools.build_site
python -m unittest discover -s tests -p test_web.py -v
node --test tests/site.test.cjs
```

To check column stability and Chinese search aliases, use an installed copy of Google Chrome with Playwright Core.

```sh
npm install --no-save --no-package-lock --ignore-scripts playwright-core@1.66.1
node tests/site-browser.cjs
```

Open `build/site/index.html` locally. You can also serve the folder over HTTP. The Pages workflow builds a fresh directory on GitHub, tests the data and calculator, then publishes only that directory from main. Use **Actions → Publish pyTome Pages → Run workflow** to refresh manually.

| Link | Data and conventions |
| --- | --- |
| [Calculator](https://wensty.github.io/pytome/#profit) | Tome sales use V3.1 difficulty, trading, popularity and rounding. The pyTome mode uses desktop sales multipliers. Both show estimated full and half costs from Main Page values and the calculator's five-bottle batch rules. |
| [Compatibility](https://wensty.github.io/pytome/#compatibility) | Rows are requested effects. Columns are added effects. Direction matters. |
| [Stock](https://wensty.github.io/pytome/#stock) | Source inventory IDs and base costs. Unlock conditions are maximum available chapter and closeness. |
| [Customers](https://wensty.github.io/pytome/#customers) | Combine dialogue keywords, accepted effects, storyline and karma. Select an effect to try it in the calculator. |
| [Elements](https://wensty.github.io/pytome/#elements) | Original element colors. Normal distance uses a strict threshold of 0.2 and short distance uses 0.07. Focus or hover a value for full precision. |
| [Merchant quests](https://wensty.github.io/pytome/#quests) | Repeated dialogue is collapsed. Distinct transcriptions remain available. |
| [Chapters](https://wensty.github.io/pytome/#path) | Progress is browser-local. Totals omit missing XP amounts. |

## Updating reference data

Edit the relevant JSON table directly for small corrections. Keep the order of effects, items and elements stable. Other tables, icons and Chinese search aliases refer to them by index. Calculator prices come from `items.json` and `effects.json`, including the fixed salt estimates.

For a deliberate refresh from the full V3.1 workbook, install pyTome and fetch the LFS snapshot first. Run `python -m tools.export_site_data` to write a candidate set to `build/site-data/`. Compare it to `web/data/`, apply only the intended changes, and rerun the checks above. The exporter expects the V3.1 worksheet layout. No scheduled refresh or spreadsheet credentials are required.
