# 词典修复工作流（fixtool / mdfix）

本文档约定使用本仓库（fixtool / mdfix）修复词典时的标准流程、常用命令以及 agent 的操作边界。
所有修复以“**源词典只读、结果写入 fixed、先验证后交付**”为基本原则。

下文命令均以**本仓库根目录**（clone 后的仓库目录，包含 `mdfix.py`、`mdxfix/`、`docs/`）为当前目录；`<词典根目录>` 指存放待修复词典的目录，`<报告目录>` 指保存 CSV 报告的目录。

## 1. 引用方式与环境

- 工具目录：本仓库根目录
- 入口脚本：`mdfix.py`（也可使用 `convert.py` / `validate.py` 兼容薄壳）
- 依赖：Python 3.10+、`mdict-utils>=1.3.14`
- 工作目录建议进入本仓库根目录后运行：

```bat
cd /d "<仓库目录>"
python mdfix.py --help
python mdfix.py audit --help
python mdfix.py fix --help
python mdfix.py rename --help
python mdfix.py slim --help
python mdfix.py noaudio --help
python mdfix.py mdd-normalize --help
```

路径包含空格、全角括号或日文时，始终使用双引号包裹完整路径。

## 2. 标准修复流程（必须步骤）

### 步骤 1：阅读说明与确认对象（只读）

1. 阅读 `README.md`（必要时同时参考 `docs/ARCHITECTURE.md`、`docs/MODES.md`、`docs/EBWIN4.md`、`limitations/`）。
2. 阅读目标目录下的 `已知问题.txt`（如存在），确认本次要对哪些词典执行什么操作。
3. 检查目标词典目录中的实际文件（`.mdx` / `.mdd` / `.css` / `.png` / 额外目录）与 MDX 头部 `Title`。

### 步骤 2：基线检查（必须，只读）

对源词典（或整个 `<词典根目录>`）执行严格审计并导出 CSV：

```bat
python mdfix.py audit --strict ^
  --report-csv "<报告目录>\audit_before.csv" ^
  "<词典根目录>"
```

记录以下基线指标：`records / articles / aliases / dup / alias_miss / href_miss /
unsafe_href / word_href / mk_link / mdd_js / mdd_hdr / res_miss`，并特别关注：

- 重复 key 是否包含多条不同正文（需要合并而非丢弃）；
- `@@@LINK` 别名链是否能解析；
- `entry://` 是否含百分号编码、不安全字符、缺失目标；
- MDD 是否非标准 `Encrypted` 头；
- 引用的资源/CSS 是否存在。

### 步骤 3：选择模式并试跑（必须，先不写入交付目录）

常规修复使用 `full`；不确定或需要保留原 HTML 时按要求选择 `index / blank / links / css`。
**写出前必须先试跑或 `--dry-run`**，建议输出到临时目录并检查日志/校验结果：

```bat
python mdfix.py fix --mode full --dry-run "<词典根目录>"
python mdfix.py fix --mode full --out "<临时输出目录>" ^
  --report-csv "<临时目录>\fix_try.csv" "<词典根目录>\<词典目录>"
```

判断是否安全的关键条件：

- 记录数/正文数/别名数没有被异常删除；
- `article_records_in`、`aliases resolved`、`multi_article_keys` 等统计符合预期；
- 没有把原有非空 `<词典名>.css` 覆盖成 0 字节；
- 校验汇总无该模式应修复的遗留项（如 `dup=0 alias_miss=0 href_miss=0 unsafe_href=0`）；
- 若工具报错或出现数据丢失迹象，**停止使用该输出**，先排查并在 `limitations/` 记录原因。

### 步骤 4：写出到 fixed（正式输出）

确认试跑正常后，写入 `<词典根目录>/fixed`：

```bat
python mdfix.py fix --mode full ^
  --out "<词典根目录>\fixed" ^
  --report-csv "<报告目录>\fix_report.csv" ^
  "<词典根目录>"
```

不使用 `--out` 时输出到词典旁的 `<词典目录名>_fixed\`。
注意：已存在的输出目录默认跳过；需要覆盖时用 `--overwrite`。重新批量修复前，确认旧的 `fixed/<Title>` 目录不会与后续 `rename` 冲突。

### 步骤 5：重命名（必须流程）

**修复写出后必须运行 `rename`**，使目录与配套文件与 MDX 头部 `Title` 一致（EBWin4 以文件名词干作为显示名与 MDD/CSS 配对依据）：

```bat
python mdfix.py rename "<词典根目录>\fixed" ^
  --report "<报告目录>\rename_map.csv"
```

`rename` 会：

- 将目录改为 `<Title>`，将 `<旧词干>.mdx/.mdd/.N.mdd/.css/.png` 同步改名为 `<新词干>.*`；
- 在 `<旧词干>.css` 被改名时，同步改写 MDX 正文中的 `<link ... href="<旧词干>.css">` 引用；
- 去掉输出目录的 `_fixed` 后缀，保留 `_slim` / `_无音频` 变体后缀；
- 幂等：已是词典原名的目录自动跳过。可先用 `--dry-run` 查看计划，并检查报告中的 `files_renamed` 与 `mdx_css_refs`。

### 步骤 6：修复后校验（必须）

```bat
python mdfix.py audit --strict ^
  --report-csv "<报告目录>\audit_after.csv" ^
  "<词典根目录>\fixed"
```

验收标准：

- `dup=0`、`alias_miss=0`、`href_miss=0`、`unsafe_href=0`、`word_href=0`、`mk_link=0`、`mdd_hdr=0`；
- `res_miss=0`；若 `res_miss>0` 是源数据缺失，必须确认无新增问题、导出清单并记录到 `limitations/`；
- 其余已知限制（如缺失资源、源 CSS 自身兼容问题）写入限制文档，不在通过项中掩盖。

### 步骤 7：阅读器验证（必须）

**EBWin4（默认无窗口验证）**：使用 EBLibCLR 查询脚本，不启动 GUI 窗口：

```bat
powershell.exe -NoProfile -WindowStyle Hidden -File ^
  "tools\ebwin4\eblib_query.ps1" ^
  -Mdx "<词典根目录>\fixed\<Title>\<Title>.mdx" ^
  -Word "<检索词>" -Method 2 -Max 1 -TitlesOnly
```

- 去掉 `-TitlesOnly` 可读取 `GetText()` 返回的正文 HTML，用于检查 `<link>`、`entry://`、合并正文、翻译标签等；
- `GetText()` 在个别图片/音频条目上可能使 EBLibCLR 原生崩溃，故每个测试单独进程、优先选择代表性安全条目；
- 在本项目自动模式下**不要加 `-ExecutionPolicy Bypass`**，直接调用 PowerShell 脚本即可；
- 不要自行启动/操作 EBWin4 窗口或用户正在使用的进程；若词典文件被 EBWin4 占用，先确认锁定原因，必要时原地写入并提醒用户重启阅读器。

**GoldenDict / MDict（后台静默检查）**：

- 不主动打开 GUI 窗口（用户明确要求时除外）；
- 检查标准 MDX/MDD 结构（头部、UTF-8、键排序、别名、`entry://`/`sound://`、MDD 资源）；
- 注意外置 CSS 未打入 MDD 时在 GoldenDict/MDict 中可能不生效；
- 无法实机验证的阅读器在限制文档中注明方法与结论。

### 步骤 8：记录限制与交付

- fixtool 功能无法解决的问题（源缺失资源、外置 CSS 打包、阅读器内核兼容等），按编号写入仓库的 `limitations/`，说明**问题、证据、影响词典、建议**；
- 将审计/修复/重命名 CSV 保存在 `limitations/` 或临时目录并在交付说明中列出；
- 最终交付说明固定输出目录、每个词典的处理状态、验证结果与未解决项；
- 源词典文件不得修改（除非用户明确要求原地模式）。

### 交付检查清单

- [ ] 已阅读 README 与 `已知问题.txt`
- [ ] 已做修复前 `audit --strict`
- [ ] 已试运行/检查修复输出，无数据丢失与 CSS 清空
- [ ] 已完成 `fix --mode full` 写入 `fixed`（或选定模式）
- [ ] 已执行 `rename` 并检查 `mdx_css_refs`
- [ ] 已做修复后 `audit --strict`
- [ ] 已完成 EBWin4 无窗口打开/检索抽查
- [ ] 缺失资源/工具局限已记录到 `limitations/`
- [ ] 源目录未改动，或已明确说明原地操作

## 3. fixtool 常用功能速查

| 功能 | 命令 | 用途 / 说明 |
|---|---|---|
| 严格审计 | `python mdfix.py audit --strict [--report-csv FILE] <路径...>` | 只读检查重复键、别名链、`entry://`、`/word/`、脚本残留、MDD 资源与 `Encrypted` 头 |
| 全面修复 | `python mdfix.py fix --mode full --out <fixed> [--report-csv FILE] <路径...>` | 去重/合并多条正文、丢 JS 占位、改写 `entry://`、恢复占位词、清理脚本/工具栏、保留/回退 CSS、规范化 MDD 头、改写 `file://` 图片路径、连字符紧凑匹配等 |
| 仅修索引 | `python mdfix.py fix --mode index ...` | 去重、修链接、恢复占位词，保留原页面脚本/样式 |
| 仅修空白 | `python mdfix.py fix --mode blank ...` | 只去重并丢弃 JS 搜索占位（注意：旧版本曾出现丢别名问题，需先试跑验证） |
| 仅修链接 | `python mdfix.py fix --mode links ...` | 只去重并改写内部 `entry://` 链接 |
| 仅修样式 | `python mdfix.py fix --mode css ...` | 去重并清理脚本、工具栏、`shortcut.css` |
| 只校验模式 | `python mdfix.py fix --mode audit ...` | 同 `audit`，不写出 |
| 重命名 | `python mdfix.py rename [--dry-run] [--report FILE] <路径...>` | 按 MDX 头部 `Title` 重命名目录与配套文件，同步改写 MDX 内 `<旧词干>.css` 引用 |
| 词典瘦身 | `python mdfix.py slim [--dry-run] [--out DIR] [--in-place] <路径...>` | 删除纯 JS 分卷、剔除 MDD 中 `.js`、连续重编号；顺带规范化非标准 MDD 头 |
| 无音频版本 | `python mdfix.py noaudio [--dry-run] [--out DIR] <路径...>` | 生成 `<词典名>_无音频`，移除 `sound://` 音频与音频分卷 |
| MDD 头规范化 | `python mdfix.py mdd-normalize [--dry-run] [--in-place] [--out DIR] <路径...>` | 将 `Encrypted` 非 `No`/`0` 的 MDD 重打包为标准 `Encrypted="No"` 头并逐条 MD5 校验 |
| 模式列表 | `python mdfix.py modes` | 查看模式预设 |
| 临时选项 | `--dry-run` / `--overwrite` / `--no-audit` / `--quiet` / `--css-extra` | 试跑、覆盖输出、跳过转换后自动审计、减少日志、额外合并 CSS 文件 |
| EBWin4 无窗口验证 | `tools/ebwin4/eblib_query.ps1 -Mdx <mdx> -Word <词> -Method 2 -Max 1 [-TitlesOnly]` | 打开、精确检索、可选 `GetText()` 获取正文 HTML |
| 分析工具 | `tools/analysis/*.py`、`scripts/collection/*.py` | 勘查/统计/历史批量脚本（非日常主流程） |
| 限制文档 | `limitations/*.md` | 记录工具能力边界、遗留问题、兼容性检查与报告 CSV |

### 常用输出规范

- 修复目录：`<词典根目录>/fixed/<Title>/<Title>.mdx|.mdd|.css|.png`（以及 `style.css`、`search-result-lists.css` 等）
- 报告 CSV 通常保存为：`limitations/audit_*.csv`、`limitations/fix_report.csv`、`limitations/rename_map.csv`
- 详细说明参考：`docs/ARCHITECTURE.md`、`docs/MODES.md`、`docs/EBWIN4.md`、`limitations/README.md`

## 4. Agent 操作权限分级

### 4.1 必须执行（硬性要求，不得省略）

1. 先读 `README.md` 与目标目录 `已知问题.txt`，再操作。
2. 源词典只读；结果写入 `fixed`（用户明确要求原地修改除外）。
3. 修复前先做 `audit --strict`（必要时导出 CSV）作为基线。
4. `fix` 写出前先 `--dry-run` 或试跑临时目录；确认不会丢别名/正文/CSS 后再正式输出。
5. 正式修复后必须执行 `rename`（按 Title 重命名目录和文件，并让 CSS `<link>` 同步更新）。
6. 必须执行修复后 `audit --strict`，并检查汇总指标。
7. 必须做 EBWin4 无窗口打开/检索抽查（有自定义显示/链接修改时需检查 `GetText()` 结果）。
8. 工具无法解决的问题必须写入 `limitations/` 文档并说明证据/影响/建议。
9. 不得擅自修改 fixtool 源码来绕过限制；不得把未经验证或损坏的输出放入 `fixed`。
10. 未经用户要求不启动 GoldenDict / EBWin4 实机窗口，不终止用户正在运行的进程。

### 4.2 Agent 可以自由执行，但**必须有依据并记录**

以下操作超出单纯 CLI 默认流程，但允许 agent 自主完成；前提是**先有可复现的证据/诊断**，并在修改后做等价性/回归验证：

1. **选择修复模式或组合工具**：依据 `audit` 结果、MDX 格式（MONOKAKIDO / 非 MONOKAKIDO）、是否存在 JS 占位/多目标链接/MDD 标准头等选择 `full`、`links`、`css`、`blank` 或 `mdd-normalize`，保留证据。
2. **修改词典内容或样式以完善显示/兼容性**：
   - 例：MDX 正文缺少 `<link rel="stylesheet" href="<Title>.css">`，而 EBWin4 的自动词典 CSS 依赖 `GetDirName()`（对非 ASCII/长词干会截断乱码）导致样式失效 → 在全部正文记录开头注入 link；
   - 例：为展示隐藏翻译字段而修改 CSS（保留原布局、避免 IE11 不支持的 CSS 变量），或针对 EBWin4 IE11 不支持 `var()` 的 CSS 做兼容改写；
   - 例：修复明显的畸形 `href`（如带标签的 `entry://複合V<indent-bracket-left>…` → 合法目标键），但必须验证目标存在且不偏离用户目标。
   - 以上操作必须：有诊断证据（审计日志、EBLibCLR `GetText()`、反射/二进制分析等）→ 做最小范围修改 → 保留原有数据与排版 → 校验记录数/键集合/内容未被破坏 → 在交付说明或限制文档中记录原因与影响范围。
3. **调整输出结构/文件命名辅助**：在 `rename` 不覆盖的场景下按 Title 生成目录结构，但必须保持 MDX 内 CSS/资源引用一致，并验证记录数不变。
4. **生成/保存报告与限制文档**：将审计、重命名、修复 CSV 以及新发现的工具局限保存到 `limitations/`（命名清晰、日期明确）。
5. **处理阅读器兼容性细节**：例如外置 CSS 未入 MDD、图片 `file://` 路径、非标准 MDD 头、重复键多正文合并策略等；须基于实际检查结果决定，并在限制文档或修复说明中记录。
6. **处理文件占用/临时故障**：当 EBWin4 等进程占用 MDX 导致 `os.replace` 失败时，可先读取验证新内容并使用原地写入（保留备份于临时目录），但必须提醒用户重启阅读器并重新校验文件 MD5/记录数。

### 4.3 Agent 可以自由执行、无需逐项依据（常规安全操作）

以下操作风险低且不改变交付语义，可自主执行，无需为每一步单独找依据：

1. 任何只读检查：`audit`、`--dry-run`、用 `mdict-utils` 读取头部/键/记录、检查 MDD 键、计算 MD5、列目录/文件大小、查看已有日志与配置、读取 `docs/` 与 `limitations/`。
2. 在临时目录中创建工作副本、试跑 `fix`/`rename`/`slim --dry-run`/`noaudio --dry-run`、保存临时日志与脚本。
3. 运行的单元测试（`python -m unittest discover -s tests`）与工具帮助/模式列表。
4. 格式化输出、选择 `--quiet`、给路径加引号、调整命令执行顺序（在不跳过必须步骤的前提下）。
5. 在既有约定目录中生成报告 CSV（如 `limitations/audit_*.csv` 等）并列出校验摘要。
6. 重复执行幂等的验证命令（如再次 `audit --strict`、`rename --dry-run`）。

> 说明：以上“无需依据”仅指无需为每个常规操作写论证，但仍受 4.1 硬性约束（不修改源、不破坏输出、不启动未授权 GUI）。

### 4.4 禁止 / 需用户确认

- 不询问用户即修改/删除源词典文件或覆盖已存在且非本次生成的 `fixed` 内容；
- 不询问即执行 `slim --in-place`、`mdd-normalize --in-place` 等原地重写源词典命令；
- 终止用户正在运行的 EBWin4 / GoldenDict 等进程，或操作真实阅读器窗口/配置；
- 修改本仓库工具源码、测试或提交 git commit（除非用户明确要求）；
- 凭空生成缺失的 MDD 资源、伪造不存在的词条或翻译数据。

## 5. 典型场景处理要点

1. **非 MONOKAKIDO 格式词典**：`fix` 认不出正文或丢失别名 → 先确认工具版本是否已支持通用正文识别（0.5.0+）；试跑检查 `article_records_in`、`aliases_in`、`multi_article_keys`、日志中的“refusing”保护；仍不适用则写限制文档，不要强行采用损坏输出。
2. **无 `style.css` 的词典**：工具应回退读取源 `<stem>.css` / 正文引用的本地 CSS，不得输出 0 字节 CSS；验证输出目录 `style.css` 与 `<stem>.css` 字节非零且与源样式语义一致。
3. **MDD 头 `Encrypted="2"`**：`fix`/`mdd-normalize` 应重打包为 `Encrypted="No"`；审计 `mdd_hdr=0`；验证 MDD 条目数与 MD5 校验通过。
4. **重命名后样式失效**：
   - 先检查 MDX 正文是否包含 `<link rel="stylesheet">`；
   - 若正文缺失 link、依赖 EBWin4 自动 `<词典目录名>.css`，注意 EBWin4 `GetDirName()` 对长/非 ASCII 词干的 8 字节截断/乱码问题：重命名为 Title 后自动 CSS 会找不到文件；应在正文注入指向 `<Title>.css` 的 link，并用无窗口 `GetText()` + EBWin4 HTML 重写规则验证。
5. **CSS 使用了 IE11 不支持的特性**（如 `var(--xxx)` 自定义属性）：EBWin4 正文视图使用 IE11（WebBrowser 控件），可诊断后将变量展开为固定值或做等价兼容改写；若不属于本次目标，则记录限制不擅自改动。
6. **隐藏翻译/附加数据展示**：优先只改 CSS，不改动数据与 HTML 结构；保留原排版尺寸/配色风格，使用 IE11 支持的属性，必要时用 `::before` 添加语言标签，空值用 `:empty` 隐藏；完成后用 EBWin4 `GetText()` 与审计验证。
7. **缺失资源 / 缺失链接**：`audit --report-csv` 与 `fix --report-csv` 导出清单；源 MDD 确实缺失的资源不得伪造，写限制文档并跳过；确实无目标的链接按工具行为转为纯文本并记录。

## 6. 相关文档

- `README.md`：工具总览与全部命令行用法
- `docs/MODES.md`：`full / index / blank / links / css / audit` 模式差异
- `docs/ARCHITECTURE.md`：处理流水线与模块职责
- `docs/EBWIN4.md`：EBWin4 导入、验证与常见问题
- `limitations/README.md`：历史修复记录、工具扩展状态与限制文档索引
