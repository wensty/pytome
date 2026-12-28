# pyTome

[Open the bilingual tools on GitHub Pages](https://wensty.github.io/pytome/) · [Site build and data notes](web/README.md)

This is a python tome for Potion Craft. Currently support:

- recipe filtering.
- Profit calculating.
- customer browsing.
- salt optimization (Salty Skirt).

## Install

Requires Python 3.10+.

Install [Git LFS](https://git-lfs.com/) before cloning this repository. For an
existing clone, run the following from the repository root to download the
bundled workbook before installing, testing, or building:

```bash
git lfs install --local
git lfs pull
```

```bash
python -m pip install -U pip
python -m pip install -e .
```

`SheetImageLoader` is now vendored in `src/pytome/utility.py`, so no extra
`openpyxl-image-loader` install step is needed.
`Salty Skirt` optimization uses `PySCIPOpt` (SCIP backend).

Initiating GUI with local environment is much faster than the one-file executable.

## Run

- initiate GUI: `python run.py`
- run CLI filter: `python query.py --help`
- open `Salty Skirt` tab to solve optimal salt recipes.
  - the optimization unit scale is handled internally (no fixed `1000` input needed).

## Build

```bash
pyinstaller --noconfirm --clean --windowed --name pyTome --paths src --add-data "src/pytome/data:pytome/data" run.py
```

### Build on Windows (local)

```powershell
pyinstaller --noconfirm --clean --windowed --name pyTome --paths src --add-data "src/pytome/data;pytome/data" run.py
.\dist\pyTome\pyTome.exe
```

## CLI Examples

```bash
# Run a quick SQL query (default: count recipes).
python query.py sql --query "SELECT COUNT(*) AS count FROM recipes"

# Filter recipes by effects and base, show 10 results.
python query.py filter --effect "Healing,Fire" --base Water --show 10

# Filter by effect tiers and ingredient range.
python query.py filter --effect-range "Healing:1-3" --ingredient-range "Lifeleaf:1-2" --show 5
```

## Data

- Package assets are bundled under `src/pytome/data/` (icons and snapshot of tome file in xlsx).
- Only `src/pytome/data/tome.xlsx` is tracked with Git LFS. Replace this file and
  use normal `git add`, `git commit`, and `git push` commands when updating it;
  Git LFS uploads the workbook through its pre-push hook. Earlier Git history is
  retained. A source archive must include the actual LFS object to be usable;
  an LFS-enabled clone is the supported source installation path.
- The bundled `tome.xlsx` was updated on 2026-11-06 from the supplied Google Sheets
  export `Potion Craft - Alchemist's Tome V3.1.xlsx`. The original XLSX is preserved
  without re-saving it through openpyxl, retaining its drawings and comments.
- External runtime data defaults to the user data directory (platform-specific),
  including `tome.sqlite3` and cache files.
- Local cache files (`Compatibility.pkl.gz`, `iconMD5s.pkl.gz`) are generated in
  the current user's data directory (platform-specific), not in package data.

## Tests

```bash
python -m pip install -e ".[test]"
python -m unittest discover -s tests -v
python -m coverage run -m unittest discover -s tests -v
python -m coverage report
```

Tests use temporary runtime directories and SQLite databases, the bundled Excel
snapshot, Qt's offscreen platform, and the real SCIP solver. No connection to the
online Google Sheet is needed. A cold run also builds workbook-derived caches.
Run the suite in a fresh Python process so test data paths are set before imports.

Coverage includes recipe validity, effect compatibility and pricing, customer
requirements and profit multipliers, batch material/gold accounting, GUI and CLI
filters, recipe CRUD and metadata, customer searches, Dull Lowlander selection,
legendary components, plotter decoding, optimizer MILP/LP and cache invalidation,
settings persistence, dropdown geometry, and full snapshot import integrity.
These checks do not replace interactive visual checks or establish that every
game formula matches every game version.

The `Tests` GitHub Actions workflow runs on pushes, pull requests, and manual
dispatch for Linux (Python 3.10 and 3.13) and Windows (Python 3.12). Each job uploads
an XML coverage report. The desktop build workflow also runs the suite before
packaging, including on release tags.
