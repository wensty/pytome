# 个人副本的投稿试验

两页已设置整页保护。文件仍保持私有。这个试验只管理 `Submission` 和 `Custom Effects`。其余页签未按公开协作要求验收。

## 更新现有项目

正式页名已去掉 `Preview · `。旧脚本会因找不到原页名而停止。更新脚本沿用原副本 ID、页签 ID 和保护范围。审核完成后，用[管理员命令](tome-refresh.md#owner-command)单独执行入库和重算。

用本地 `build/TomePilot.gs` 的全文替换原独立项目中的 Code.gs，保存并运行一次 **syncTomePilot**。原有的 tomePilotEdit 触发器继续使用。同步时会按审核状态重新设置两页的编辑范围，原先按编号保留的 Pending 投稿也将开放。若有需要保留的投稿，先将其设为 Reviewing，核对锁定后再开放共享。仅更新表格下拉菜单不会更新触发器代码。

## 一次性安装

1. 用副本所有者的账号打开 [Apps Script 首页](https://script.google.com/home)，选择 **新建项目**，命名为 **Tome Pilot**。保持项目私有。表格「扩展程序」打开的是原来的绑定项目，保留其中的文件和触发器设置。
2. 打开本地 `build/TomePilot.gs`，把全文粘贴到新项目的 `Code.gs`，替换空白示例。核对顶部的 `TOME_COPY` 与个人副本网址中 `/d/` 和 `/edit` 之间的 ID 一致。不要填社区原件的 ID。
3. 在左栏 **服务** 旁点 **+**，选择 **Google Sheets API**，使用 v4 和默认标识符 `Sheets`，点 **添加**。默认 Cloud 项目会自动启用 API。若改用自管 Cloud 项目，还应在对应项目中启用 Sheets API。参见[高级服务设置](https://developers.google.com/apps-script/guides/services/advanced)。
4. 保存，从顶部函数列表选 **installTomePilot**，点击 **运行** 并核对授权。独立项目需要读写表格、管理自身的触发器。Google 授予的表格权限可能涵盖账号可访问的其他表格。代码把请求限定在副本 ID 和两个页签 ID，不访问 Plotter、Discord 或其他外部网址。无需部署网页应用、安装插件或单独添加触发器。
5. 如果 99 个编号均为空白草稿、Pending 或 Needs edits，同步后会输出 `Verified both tabs. 99 open tickets, 0 locked.`。这里的 open 包括已经填写的开放投稿。左侧闹钟图标下应有一条 `tomePilotEdit` 的「来自电子表格 → 修改时」触发器。重复运行安装函数会同步状态，同一账号下不会重复安装。

## 用空位验收

选择内容为空的编号。当前 `SUB-100` 对应投稿第 104 行、效果编辑第 202 行。若表格排序改变，按编号查找。不要用真实投稿做实验。

1. 展开 K 列后的列组，在空白 L 格粘贴完整的正式版或 beta 版 Plotter 网址。单格首次粘贴会自动补空白 E、U–BZ 和 CA–CC 中有记录的用量。保留已填数值和 0。重复替换网址、批量粘贴、公式、未知路线和锁定行都不会自动导入。
2. 在 B 选择 **Reviewing**。等 A 列编号出现 `Locked for review on both tabs.` 的备注，再重新核对配方和做法链接。此时同编号的两页输入都应锁定。所有者始终可以编辑，不能凭所有者能否打字判断保护是否生效。可在「数据 → 保护工作表和范围」查看两个 `PyTome pilot` 保护的例外。
3. 核对完成才选择 **Accepted**，等编号备注出现 `Accepted after locking both tabs.`。直接从开放状态选 Accepted 会先锁定，需返回 Reviewing、等待确认并重新检查。此项目不运行发布程序。请在测试结束前撤销测试状态。
4. 选 **Needs edits**，等待编号备注消失，两页恢复可填。只清除刚刚输入和导入的测试值。要恢复原空位的 B 格公式，可从相邻未使用行的 B 格仅复制公式。第 104 行原式为 `=IF(C104="Add effects","","Pending")`。

## 哪些格子允许填写

| 位置 | 开放时的可编辑范围 |
| --- | --- |
| Submission | D–E 做法链接和基底，L–M 路线和日期，O–CE 手填挑战、素材与盐 |
| Custom Effects | 对应上行 B–C 快选和搜索，I–AW 等级。下方 Final 行保持受保护 |

所有编号采用同一规则。B 格为空、原始草稿公式、Pending 或 Needs edits 时开放。Reviewing、Accepted、Filed、Duplicate、Declined 和未识别状态都锁定。两页按编号配对。共享后，任何有开放区域编辑权限的人都能修改或撤回其中的投稿。二次确认仅防误操作，不能验证投稿人身份。

## 清空一条未入库的投稿

点 Submission 中的配方名会跳到 Custom Effects 的 B 列 Quick pick。向右一格，打开同一编号上行的 C 列 **Find effect**。前两项是 **Withdraw draft** 和 **Confirm withdrawal**。先选第一项，再在同一格选第二项。清空 C 或改选效果可取消。所有编号都显示这两项，脚本只允许撤回开放的投稿。

确认后会清空本编号在两页的开放输入，包括操作链接、用量、效果和手工挑战字段，保留编号、审核状态和公式。脚本在写入前复核两页保护和输入。不要依赖一次 Ctrl+Z 恢复两页。此操作只校验开放状态，其他编辑者也能清除开放草稿。

若触发器不可用，按编号手工清空输入。保留两页的行、格式、数据验证、生成列和 Final 行。

1. 在 Submission 找到编号，点该行的配方名，定位到 Custom Effects 中的同一编号。在上行清除 B–C 和 I–AW 的值。只清除 Quick pick 会留下手填等级，只清除等级则会恢复预设。
2. 点编号返回 Submission，清除同一行 D–E、L–M 和 O–CE 的值，包括手填的 0。不要碰 B 列和自动计算的 N 列。检查 C 恢复 Add effects。
3. 若 B 原有草稿公式，清空效果后它会自动显示空白。若管理员曾把 B 改成固定状态，需由管理员从相邻的空白投稿位复制 B 列公式，选择仅粘贴公式，再核对两页的保护。仅将状态改为 Declined 会保留投稿内容并锁定。已入库的记录需保留，清空投稿不会撤销入库。

## 填入预计盐量

首次向 L 粘贴完整链接时，独立脚本会把虚无盐、月盐、日盐的正估计值写入 CA–CC 的空格。点击第 4 行右侧的 Salts 核对用量。生命盐和贤者之盐仍在 CD–CE 手填，估计值和实测值不一致时以手工修正为准。

## 挑战标记和编号

Amount 在展开时按用量显示，和选择效果的顺序无关。单种一份为 B，多份为 L。多种各一份为 H，有重复为 A。零普通素材配合贤者之盐为 Z，空位显示空白。其他六个挑战字段仍可手选。

SUB-038 已从两页移除。当前有 99 个编号，末尾的无编号空间隐藏并锁定。普通撤回保留原编号，其他投稿留在原位。New entry 从上往下复用第一个空闲的开放编号。读取、审核和入库会继续处理空位之后的记录。管理员工具 `tools/tome_queue.cjs` 另行移除指定的已锁定编号，按两页各自的顺序移动其余输入，保持原编号和保护。清理时不分配新编号。仅在可用空位不足时再补充，当前未安装自动扩容触发器。

## 副本试验记录

新版用 SUB-100 测试了一次 beta 路线和双页撤回。通过 Sheets 接口执行脚本生成的更新，基底为 Water，普通素材 3 份，月盐 15 粒、日盐 1,499 粒。撤回后两页输入已清空，编号、公式和保护保留。独立项目更新后还需核对实际浏览器事件。

31 条旧路线逐步与 Node.js zlib 解压结果交叉核对，步骤一致。以下三条的普通素材数量和手填记录有差别。实际操作可能包含路线未记录的步骤，原记录保留。

| 编号 | 素材 | 路线中的加入次数 | 投稿量 |
| --- | --- | ---: | ---: |
| SUB-004 | Tangleweed | 12 | 16 |
| SUB-005 | Tangleweed | 12 | 15 |
| SUB-017 | Goodberry | 27 | 32 |

## 异常与停用

- 没有确认备注就暂缓审核。在独立项目的 **执行记录** 检查错误，运行 **syncTomePilot** 重新按当前 B 列同步保护。它会重建两页的编辑例外。避免手工维护同名的保护。结构或权限检查失败时先核对标题、编号、整页保护和所有者名单。
- [可安装触发器](https://developers.google.com/apps-script/guides/triggers/installable) 以创建者身份运行。Google 提醒独立项目的使用者可能需要至少查看项目的权限。保持本项目私有，其他用户无法触发时继续手填。API、脚本写入和本项目忽略的多格粘贴不会触发这里的自动同步，此时手动运行 **syncTomePilot**。同步不批量导入旧链接。
- 保护与备注在一个 [Sheets 批量更新](https://developers.google.com/workspace/sheets/api/reference/rest/v4/spreadsheets/batchUpdate) 中提交。脚本锁只协调同一项目的运行。网页编辑可能发生在读写之间，导入后应复核数值。避免在有人填写时排序、移动列或更换模板。排序后重新同步。入库程序需要重新读取两页保护和已审核数据。
- **stopTomePilot** 只删除当前账号为此副本安装的试验触发器，保留两个页签当时的保护和输入。停用后若要继续切换审核状态，请运行 **syncTomePilot**。

## 维护

在仓库根目录运行 `node tools/build_tome_pilot.cjs <个人副本ID>` 重新生成单文件。构建器合并 `tools/tome_pilot.gs` 和 `tools/submission_menu.gs` 中的解码与填空逻辑。生成物在忽略的 build 目录中。修改后运行 `node tests/tome-pilot.test.cjs` 和 `node tests/tome-submissions.test.cjs`，再更新独立项目。

Google 的[绑定脚本文档](https://developers.google.com/apps-script/guides/bound)说明容器和绑定脚本共享权限列表。单次观察到某个链接编辑账号无法更改源码，仍不足以证明脚本对所有编辑者都只读。不要把管理员触发器放入绑定项目或向投稿者开放独立项目的编辑权限。
