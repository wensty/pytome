# Refreshing reviewed submissions

The [native job](../tools/tome_refresh.cjs) targets the English workbook with 21 tabs.
The library and editor retain their numeric sheet IDs. The old prefix has been removed.
Existing owners should update their private [review trigger](tome-pilot.md) after the rename.
The [preview job](../.github/workflows/sheet-preview.yml) still builds an offline workbook from the bundled XLSX.

## What a run does

1. Read ticket IDs, review states and their notes. Without a literal **Accepted**, normal runs skip the libraries and SCIP. The queue can still be maintained on its own.
2. Pair the two submission tabs by ticket, including tickets after gaps. Require the review receipt in protected column A and the matching locks on both tabs. Recompute the final tiers from Quick pick and the manual overrides. A displayed formula cannot approve a ticket.
3. Read the three libraries and the prices on Home. Rebuild the identity lookup from registered PT IDs, maps, complete tier vectors, ingredients and salts. Keep existing IDs and append new ones. Compare within the batch too. Registered rows must stay in the workbook, including discontinued IDs. Do not physically delete master rows in this pilot.
4. Recompute the baseline and candidate results with the same model. All six strong potion and machine rankings use the Home presets. For each rule and cost metric, read the displayed PT IDs in column L. An eligible current winner keeps its place on an exact cost tie. The lowest numeric PT ID breaks any remaining tie. The Lowlander matrix considers each effect independently. The two impossible salt-free slots stay in place.
5. Check the batch candidates by minimum required tiers. A mixed recipe can qualify. If none of the new routes qualifies, reuse both baseline solutions. Otherwise solve the ingredient and gold objectives independently and verify batch rounding and salt balances. Reject the entire batch if the solver fails, a ticket has an impossible salt-free tier or the live sheet disagrees with a checked target value.
6. Plan a single Sheets batch with new library rows, six optional challenge fields, automatic Amount, review outcomes and changed output cells. Preview the plan before enabling writes. Check inputs again before publishing and verify the new master rows, review states, changed values and recipe links afterwards. A network failure after a write requires readback before retry. Google guarantees atomicity for [the batch itself](https://developers.google.com/workspace/sheets/api/guides/batch). Web edits can occur between the final read and the write.

## Completed tickets

The **Review** cell note records the ticket ID, final status and UTC timestamp. **Filed** and **Duplicate** receive this note in the publication batch. The private edit trigger stamps **Declined** when locking the ticket. With an older trigger, the first refresh that sees a locked decision starts the clock. Reopening a ticket resets its clock when observed. The recipe date is independent.

A completed ticket stays for at least 72 hours. The next successful publishing run checks both locks and the receipt, reads the input grids twice and compacts both queues in a separate batch. Remaining tickets keep their IDs and relative order. New blank IDs at the end restore capacity. The job verifies the new positions, inputs, links and edit permissions. A missing clock starts a new hold. Only an explicit owner migration note on a historical Filed row permits immediate retirement. Unexpected notes are preserved.

Review the dry run first. The **Tickets retired** count is a projection in a dry run. If publication succeeded but maintenance failed, check both tabs before retrying. Avoid concurrent edits during compaction. Threaded comments can stay at their old coordinates. Put long-lived discussion on the registered recipe.

## Recipe names

The name beside **Final** follows Quick pick until a contributor enters any tier override, including zero. It then follows the final effects. Long combinations use a compact label on the two input tabs. Custom Recipes retains the full generated name. Contributors can type a custom name in that same cell and clear it to restore automatic naming. The private trigger restores the display formula after a single-cell clear. The publisher also accepts an empty cell as automatic. Replace the private script and run `installTomePilot` once to update draft permissions.

The publisher matches the final tiers from **Submission · Effect Editor** against the presets for **Single effect Recipes** and **Legendary Recipes**. A literal custom name or an unmatched vector sends a new recipe to **Custom Recipes**. All three libraries participate in calculations. Exact duplicates retain the first ID, name and library, with room for additional methods.

When new recipes are filed, the job groups the affected library by effect and descending tier or by existing legendary slot. Within a group it orders by base, salt-free first, ingredient equivalent, gold and PT ID. Custom Recipes retains its original order. The job moves whole rows and repairs internal links in the results and Lowlander matrix in the same batch. Use PT IDs for long-lived references. Row numbers in external bookmarks can change.

For a one-time catch-up, select **regroup** on a manual run. Leave **publish** unchecked to preview. Publishing also processes any locked approvals. An already ordered library needs no moves. An empty scheduled queue still costs one Sheets read.

An independent manual edit to a registered recipe, prices or the model does not schedule a full rebuild. Keep those changes separate and reconcile the baseline first. Queue maintenance never removes library rows. The job does not delete comments, update Profitable or publish to the legacy community workbook. Existing Salty Skirt ingredient columns stay in place. A new ingredient column is inserted before the salts if needed.

## Owner command

The [administrator script](../tools/tome_admin.py) uses your browser to sign in and runs Node and the Python solver locally.
The private Apps Script handles editing and review locks. Running `syncTomePilot` alone never imports a recipe.

1. Use Node 22 and Python 3.12. Install the optional tools with `python -m pip install -e ".[admin]"` from the repository root.
2. The script reads the one configured spreadsheet ID from `build/TomePilot.gs`. If missing, generate it with `node tools/build_tome_pilot.cjs YOUR_PRIVATE_COPY_ID`. Keep the file private.
3. In your own Google Cloud project enable Sheets API and Drive API, configure Google Auth Platform and add your owner account as a test user when appropriate. Download a [desktop OAuth client](https://developers.google.com/identity/protocols/oauth2/native-app). Keep its JSON outside the repository, for example `~/.pytome/client.json`. Use `--client PATH` to supply a different location.
4. Run the first command and review each proposed ticket, destination ID and status under `receipts`. Run the second when ready. Each invocation reads the current approvals, so avoid changing the queue between runs.

```sh
python tools/tome_admin.py
python tools/tome_admin.py --apply
```

The browser returns to a temporary loopback port. The script requests read-only Drive metadata and read-only Sheets access for a check, or Sheets write access for publication. These scopes cover more than the target file. The script checks the configured ID, spreadsheet type, trash state, [ownership and edit capability](https://developers.google.com/workspace/drive/api/reference/rest/v3/files) before starting Node. A shared-drive file or an editor account fails the ownership check. The program keeps the short-lived token in memory and passes it to Node through the child environment. The solver never receives the token. Credentials from the Drive connector cannot be reused for this command.

## Workbook inputs

The eight element columns on Home list seven ingredients each. Name rows run from 47 to 65 in steps of three, with prices immediately below. Universal names are in A69:B69 and their prices in A70:B70. The reader validates all 58 names against the library headers and requires positive numeric prices. The two preset columns are C13:C17 and E13:E17. The solver outputs in G:H are never used as presets.

The rankings open current PT records directly. Comment on the ID in A. B contains the label and I the base. J is reserved for Plotter and L for other media such as Discord and Bilibili. K shows the earliest known date. A single link in either category opens directly. Select a count such as **Plotter ×2** to compare links on **Source Index**. Both links are visible to guests. Select the PT ID to return to the recipe.

The protected index holds one row per additional URL, grouped by PT ID. E stores the first link in that category and F stores the additional URL. Each category jumps to its own first pair. Insertions preserve existing discussions and the publisher updates links in both directions during regrouping. The compact libraries start ingredients in P, salts in BV, effect tiers in CA and challenge flags in DQ. Submission keeps its original positions. The reader also supports the earlier five-column layout.

The number in a label such as **Plotter 1/2** counts links in that category. When the recorded actions can be compared, a second line can show the first differing operation. These previews are generated locally and do not verify the potion or assign a challenge set to a specific route. Custom link captions are preserved. Salty Skirt uses the icon references in row 2 to identify ingredient columns against Normal III N4:BX4. Keep the linked icons intact when editing that table.

In Submission, paste one primary Plotter link in L. In D, enter extra Discord, Plotter or other instruction URLs on separate lines within the same cell. A duplicate approval adds only distinct URLs to the same PT ID. Existing methods and flags are preserved. The publisher and desktop reader support up to 64 links per recipe and 16,000 characters per URL. Excess input stops publication before writing. M records the editable submission date. When filing, the publisher copies this calendar day into K of the library, even for a recipe without links. A duplicate can fill a blank date or supply an earlier one. Leave unknown dates blank. Use a Sheets date or YYYY-MM-DD. Neither acceptance nor cleanup determines the recipe date.

After a structural change, run the workflow manually with **inspect** selected and **publish** cleared. It checks all three libraries even with an empty queue. Ordinary scheduled runs still use a single Sheets read when idle.

## Direct token mode

Use Node 22, Python 3.12, the Git LFS workbook and `python -m pip install -e .`. Set `PYTHON` if the Python executable is outside PATH. For a live check supply `TOME_SHEET_ID` and a short-lived `TOME_ACCESS_TOKEN` in the environment. Keep both out of the repository.

```sh
node tools/tome_refresh.cjs --dry-run
```

Use `--apply` only on the intended pilot after reviewing the dry run. Credentials need access to the workbook and all protected destinations, including the review column. Authorize only the pilot. Do not loosen the owner-only review protection to make a job pass. If a publisher cannot see the protection editors or cannot write the protected review cells, keep publication disabled and use the authorized owner's local session. An administrator can run the same command with the owner's short-lived token.

The offline command consumes the JSON format returned by `sheetsClient.read()`. Omit private links or replace them with test links before keeping a fixture. The local simulation accepts a list of Pending or Needs edits tickets. It creates mock review receipts in memory and has no network writer.

```sh
node tools/tome_refresh.cjs --snapshot build/refresh/manual.json SUB-003 SUB-039
node tests/rehearse-tome.cjs build/refresh/manual.json build/refresh/target-values.json
```

The second command simulates all Pending tickets against a snapshot with no actual approvals. Its optional second argument contains the old changed cells as [page offset, one-based row, one-based column, value] arrays. It applies value updates in memory and requires a second pass to emit zero requests. The fixture files are private, ignored build products. No Google authorization is needed for this test. It does not simulate rendering, comment movement, Google permissions or formula recalculation after a write.

## GitHub Actions

The [workflow](../.github/workflows/tome-refresh.yml) runs on `wensty/pytome` main at 00:37, 08:37 and 16:37 UTC, eight hours apart. GitHub may [delay scheduled jobs](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule). The separate offline workbook preview has its own schedule. A concurrency group serializes automatic and manual runs.

| Setting | Purpose |
| --- | --- |
| Secret `TOME_SHEET_ID` | Native ID from the local standalone script |
| Secrets `TOME_GOOGLE_CLIENT_ID`, `TOME_GOOGLE_CLIENT_SECRET`, `TOME_GOOGLE_REFRESH_TOKEN` | Owner consent for a dedicated project with the per-file scope |
| Variable `TOME_REFRESH_MODE` | Unset or `off` runs self-checks only. `dry-run` checks live approvals. `apply` enables publication. |

### Connect the workbook owner

1. Use a dedicated Google Cloud project. Enable Google Drive API, Google Sheets API and Google Picker API. Configure Google Auth Platform for your account and the [drive.file scope](https://developers.google.com/workspace/drive/api/guides/api-specific-auth). Use only this workbook with the project. The grant covers every file authorized for that app. An external app in Testing typically needs [reauthorization after seven days](https://developers.google.com/identity/protocols/oauth2#expiration).
2. In Google Auth Platform, add your Google account under Audience → Test users if using External / Testing. Choose Clients → Create client → Desktop app and download its JSON to `~/.pytome/client.json` outside this repository. The [desktop Picker](https://developers.google.com/workspace/drive/picker/guides/desktop-mobile-picker) opens during consent. No separate API key is needed.
3. Use the local owner setup above to install the optional dependencies and generate `build/TomePilot.gs`. Sign in to GitHub CLI as the repository owner. Run `python tools/connect_tome_actions.py` in the project directory. Sign in as the Google file owner and select only the V3.11 file. The helper checks the selected ID before exchanging the code, then verifies ownership and both editor tabs. Check the target and type `CONNECT` in the terminal to install Actions secrets through stdin and start a dry run.
4. Inspect the [run summary](https://github.com/wensty/pytome/actions/workflows/tome-refresh.yml). After a successful live check, run `gh variable set TOME_REFRESH_MODE --repo wensty/pytome --body apply`. Alternatively, running the connector with `--enable` enables scheduled publishing immediately and still requests a dry run first.
5. To [run manually](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/manually-run-a-workflow), choose **Actions → Tome V3.11 refresh → Run workflow** on main. Leave **publish** unchecked for a dry run. Only the repository owner can manually publish in `apply` mode. A dry run suppresses writes in code. The underlying per-file grant can write.

The job stops when Google refuses the grant or the title and ID checks on the managed tabs fail. The owner should be the only person able to modify trusted workflows. Anyone with the ability to change those workflows could use repository secrets. Review write access before adding collaborators. Set `TOME_REFRESH_MODE` to `off` to pause live access. Revoke the Google grant and delete the four secrets to disconnect permanently. Neither the workbook nor its sharing settings need to be public.
