# Feishu result directory

The Chinese mirror uses the Base result directory for interactive recipe cards. The Sheets homepage points to the directory in E2. Readers need access to both documents. The icon pages retain native jumps where available. A Sheets URL can open a new tab when no native jump exists for the PT.

The refresh workflow accepts the repository secret `TOME_FEISHU_CATALOG`. Keep the destination and table IDs private. Use this JSON shape with the wiki URL of the existing Base and the three existing table IDs.

```json
{
  "url": "https://example.feishu.cn/wiki/EXAMPLE123",
  "tables": {
    "配方库": "tblRecipes",
    "结果目录": "tblResults",
    "无盐单材料": "tblMatrix"
  }
}
```

The same Feishu app needs access to resolve the wiki node and read and edit the Base. An empty secret leaves the original Sheets-only workflow in place. Do not recreate the tables or their views. This publisher checks the schema of an initialized catalogue. It does not create the schema or change sharing.

For a read-only run, select **inspect** and leave **publish** and **regroup** unchecked. Check the three catalogue counts in the job summary. Each reports the number of proposed record changes. The Sheets counters cover display changes and native link availability separately.

Both projections use the same Google export. The publisher validates references before sending writes, upserts library records by PT, reads back their record IDs and updates result slots and matrix combinations in place. New combinations can reference several PTs. Retired slots keep their identity. Missing master PTs, changed library assignments, ambiguous identities and unusually large deltas stop the run for review.

The two services do not share a transaction. If publication stops between writes, first run a read-only check. A subsequent publish compares the actual Base data again and replays pending display writes. The Google mirror manifest advances only after both publication steps succeed. Never start a second publisher concurrently.
