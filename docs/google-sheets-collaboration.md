# 大典协作与定时发布方案

## GitHub Actions 试算

[Tome sheet preview](https://github.com/wensty/pytome/actions/workflows/sheet-preview.yml) 使用仓库里的 `src/pytome/data/tome.xlsx` 快照，仅读取仓库内容和 Actions 运行记录。无需 Google 凭证。当前没有连接在线文档、调整保护范围或写回数据。

- 默认每小时第 17 分钟检查一次。`main` 上的计算代码、快照、打包配置或工作流变化也会触发检查。
- 打开 **Run workflow** 手动重算。取消勾选 `force` 可测试与定时任务相同的检查流程。
- 检查时从 Git 索引读取代码和数据的版本，包括 LFS 指针。若已有相同输入且仍可下载的成功试算，摘要会给出原记录的链接，跳过 LFS 下载、安装与求解。快照中任何内容变动都会改变指针，包括单独改动投稿页。在线版将只比较正式输入。
- 运行成功后在 **Artifacts** 下载 `tome-preview-…`，保留 30 天。压缩包内有 `tome-preview.xlsx`、`report.json` 和 `summary.md`。工作流限时 12 分钟，任一目标超过 10 轮仍未收敛或供需校验失败时不上传。未到期的旧结果仍可查阅。

本地复现可在安装项目后执行以下命令。

```sh
git lfs pull --include="src/pytome/data/tome.xlsx"
python -m pytome.sheet_preview --output build/preview
```

工作簿使用静态数值。原料价来自 `Main Page`，配方沿用桌面端读取的 `Recipe Dump` 及两个手工补充页，排除隐藏项和已撤回的 424 日盐减速路线。投稿不参与计算。

| 工作表 | 如何核对 |
| --- | --- |
| 盐价 | 两个目标分别调用 SCIP，表中是考虑炼盐循环消耗后的每粒当量 |
| 配方成本 | 按单瓶和批量分别列出金币、素材当量，批量列已折算为每瓶 |
| 无盐单材 | 每个地图、效果、原料组合优先取效果等级高、附带效果少、用量低的记录，不覆盖原表手工状态 |
| 炼盐订单 | 汇总同一订单内的用料，按批量系数逐项向上取整 |
| 炼盐选方 | 每个药剂位的要求、实际效果和单瓶用料。基底缺失的补充配方标为橙色 `Unknown`，仍可参与炼盐，入选后在摘要中列出供复核 |

## 后续接入 Google 表格

以下按带图精简版 `tome-community.xlsx` 的布局规划，需在接入在线副本时核对实际范围。

### 投稿与审核

保留大典中直接填写 `Submission Dump` 的操作方式。投稿经过审核、进入 `Recipe Dump` 后才参与计算。一次审核多条投稿时，可以先整理完再一起入库。

| 区域 | 建议的写入权限 | 定时任务的行为 |
| --- | --- | --- |
| `Submission Dump` 的投稿输入区 | 投稿者、审核员 | 不读取为求解输入，不排序、不清空、不回写 |
| 投稿表头、审核状态和已归档记录 | 审核员 | 跳过 |
| `Recipe Dump`、已核准的补充配方 | 审核员 | 仅读取正式记录，沿用隐藏和撤回规则 |
| `Main Page` 的原料标价、批量参数、炼金机需求 | 管理员 | 仅读取指定区域 |
| 人工验证的单材状态、图标、批注和署名 | 维护者 | 不覆盖，单独维护生成的结果表 |
| 五种盐的两套成本、推荐配方、含盐榜单、无盐单材表和发布状态 | 发布账号、所有者 | 只更新指定结果区域 |

### 同一文件内开放投稿

1. 用所有者账号把副本转换成原生 Google 表格。逐页设置“限制谁可以编辑”，不要只显示警告。默认整页保护，在投稿页设置可编辑例外。API 对应 `warningOnly: false`、明确的 `editors` 和 `unprotectedRanges`。文件只读者不能通过例外获得编辑权。[Google 工作表保护](https://support.google.com/docs/answer/1218656?hl=zh-Hans) · [ProtectedRange](https://developers.google.com/workspace/sheets/api/reference/rest/v4/spreadsheets/sheets#ProtectedRange)
2. 当前副本中 `Submission Dump` 前三行是表头，第 4 至 45 行是已有投稿，第 46 行是唯一预留的空白行。上线时先预留一批空行并复制输入格式。若选用第 46 至 145 行作为首批空位，可开放下列范围，等导入后按实际表头复核。既有待审记录是否允许作者继续修改由维护者决定。

   | 样例范围 | 内容 |
   | --- | --- |
   | `A46:C145` | 名称、等级、地图 |
   | `F46:H145`、`J46:J145` | 加热、基底、研磨、搅拌 |
   | `Q46:Q145` | 日期与来源记录 |
   | `T46:CD145` | 58 种原料和 5 种盐的数量 |
   | `CF46:CF145` | Plotter 原始链接 |

3. 保留分类、成本、素材当量和图标区域的保护。入库前核查实际效果、等级、地图、用量和链接，保留作者与来源。可编辑例外区是共用空间，投稿者可改写彼此的内容。仅开放输入区也不等于只允许追加。
4. 同一文件的编辑者有权修改其[绑定脚本](https://developers.google.com/apps-script/guides/bound#access_to_bound_scripts)，而[安装型触发器](https://developers.google.com/apps-script/guides/triggers/installable#restrictions)以创建者身份运行。将具备管理员写权限的求解与发布任务放在表格外。不要把凭证存进表内或绑定脚本。

如果开放给任意持链接的玩家，建议大典本体公开只读，`Submission Dump` 放在单独的投稿文件中，或由 [Google 表单](https://support.google.com/docs/answer/2917686?hl=zh-Hans)接收投稿。独立投稿文件仍可沿用原来的图标、颜色与列布局。表单适合要求玩家只能新增投稿的情况。

### 定时刷新

建议先每小时第 17 分钟检查一次，另保留管理员手动刷新入口。定时检查不等于每次都重新求解。只要正式输入没有变动，就沿用上次结果。查询、浏览和待审投稿不触发求解。

| 变动 | 处理范围 |
| --- | --- |
| 仅投稿箱变动 | 跳过 |
| 仅正式配方的署名、链接或备注变动 | 刷新相关展示，复用求解结果 |
| 仅原料价格变动 | 重新计算金币目标及受影响的榜单，复用素材目标 |
| 正式配方变动，炼盐候选集合不变 | 更新受影响的配方表和无盐单材表 |
| 炼盐候选、批量参数、产量、需求或模型变动 | 两个目标分别求解，再重建受影响的展示页 |

### 发布任务的执行顺序

1. 同一份大典只允许一个发布任务运行。按固定工作表 ID 和表头读取已核准的输入，按稳定标识排序后计算版本指纹。排除投稿箱、生成结果、时间戳和上次推算的盐价，避免任务反复触发自己。
2. 首次迁移要核对 `Salty Skirt` 和 `Salty X (Gold cost, under test)` 两个手工页提供的补充配方。将其效果和用料整理为可读字段，保留来源。缺少候选或识别失败时报告给管理员，不静默舍弃。生成的炼盐方案另写新页。
3. 对变动的目标调用现有 Python / SCIP 求解器。保留订单内同种用料汇总后的批量取整。金币最少与素材最少分别记录所选配方、消耗、产量、每粒当量及迭代次数。内部比较使用完整精度，最终表格按显示格式取舍小数。
4. 设置运行时限和迭代上限。达到上限时必须能区分未收敛与正常收敛。校验五种盐、两套结果、供需平衡和候选来源。任一目标失败或结果不完整时保留上次成功版本。
5. 发布前再次检查正式输入指纹。如果变动，丢弃过期结果。一次 [spreadsheets.batchUpdate](https://developers.google.com/workspace/sheets/api/guides/batch) 更新所有受影响的结果值、旧数据尾行和发布版本。仅更新指定字段，保留格式、保护和批注。批量写入的原子性不覆盖此前的读取，发布后还应复核输入版本，必要时标记待刷新。
6. 首页标注最近成功发布时间、数据版本和计算参数。最近检查时间、跳过理由与失败原因保留在任务日志。未变化时不写表。

### 调度选型

- **GitHub Actions** 可用 `schedule` 加 `workflow_dispatch`。公开仓库连续 60 天无仓库活动会自动停用定时工作流。表内编辑不会形成仓库活动。定时任务可能延迟，建议错开整点并保留手动入口。[GitHub 定时事件](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)
- **Cloud Scheduler + Cloud Run Jobs** 适合长期不改代码、持续有人投稿的情况。可定时启动同一个 Python 求解任务，独立于 GitHub 仓库活动。[Google Cloud 定时任务](https://docs.cloud.google.com/run/docs/execute/jobs-on-schedule)
- 使用专门的发布身份，只共享目标文件，明确允许写入的结果页。在 GitHub Actions 上可用 [Workload Identity Federation](https://cloud.google.com/iam/docs/workload-identity-federation-with-deployment-pipelines) 获取短期凭证，限制到维护仓库的受信任分支。

### 上线前验收

- 用普通投稿账号确认可以填写预留行，不能改表头、审核状态、正式库或生成结果。
- 只改投稿，不应启动 SCIP，刷新过程不能覆盖正在填写的记录。
- 审核入库后确认下一次运行发布新版本。重复执行相同输入应跳过求解和写回。
- 模拟计算期间再次审核、求解未收敛、权限丢失和写入失败。检查上一版仍可阅读，下一轮能恢复。
