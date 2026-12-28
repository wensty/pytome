# pyTome on GitHub Pages

[Open the tools](https://wensty.github.io/pytome/). Choose English or 简体中文 in the header. Names and dialogue are taken from the community’s Alchemist’s Tome V3.1. The app runs entirely in the browser. Language and chapter checks use local storage.

After installing pyTome and fetching the LFS workbook, run these commands from the repository root with Node 22 available.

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

The exporter is specific to V3.1. Check drawing headers, names, table sizes and prices when replacing the workbook. No spreadsheet credentials, live queries, or solver service are used.
