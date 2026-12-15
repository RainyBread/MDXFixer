# mdfix — MDX 词典修复工具

用于批量修复 MONOKAKIDO 导出的 MDX 词典在 EBWin4 / GoldenDict / MDict 类阅读器中的常见问题：

- 查询后空白页：同一词条键下同时存在 JS 搜索占位和正文，先命中了占位记录；
- 内部跳转失效：`entry://` 链接包含日文/中文，或被百分号编码；
- 搜索占位词无法命中：`data-mk-search-query` / `data-mk-search-route` 记录依赖 JS；
- 样式/资源：`style.css`、`<词典名>.css`、`.mdd` 图片/音频/字体需要与 MDX 同目录配对；
- **词典瘦身**：删除已无引用的纯 JS 分卷，从主 `.mdd`（及其他保留分卷）剔除全部 `.js` 条目并重编号；
- **无音频版本**：生成 `<词典名>_无音频`，移除音频分卷与 MDX 中的音频控件；
- **词典重命名**：读取 MDX 头部 `Title`，把词典目录及配套文件（MDX/MDD/CSS/图标）自动改为词典原名；
- **非 MONOKAKIDO 兼容**：不依赖固定正文前缀识别正文；重复键的多条正文合并保留；缺少 `style.css` 时回退读取源 CSS；`file://images/...` 归一化为相对路径；
- **MDD 头规范化**：把 MDD 中 `Encrypted="2"` 等非标准头重打包为 `Encrypted="No"`；
- **链接与审计扩展**：连字符/空格宽松匹配缺失目标、`entry://#fragment` 转为同页锚点、遗留缺失目标转为纯文本并写入报告、审计解析别名链，`--report-csv` 导出缺失资源/链接清单。

工具只读取原词典，修复结果写入新目录，不修改源文件（`slim --in-place` 为显式原地模式）。

## 环境

- Python 3.10+
- [mdict-utils](https://github.com/liuyug/mdict-utils)：`pip install "mdict-utils>=1.3.14"`

在本目录直接运行即可，无需安装：

```bat
python mdfix.py
```

也可以安装为命令：

```bat
pip install -e .
mdfix
```

## 快速开始

### 交互模式

```bat
python mdfix.py
```

按提示输入词典位置（`.mdx` 文件或目录）、选择修复模式、确认输出位置即可。

### 命令行模式

```bat
:: 全面修复单本词典
python mdfix.py fix "D:\dicts\旺文社古語辞典\旺文社古語辞典.mdx" --mode full

:: 批量修复一个目录（递归查找 .mdx）
python mdfix.py fix "D:\dicts" --mode full --out "D:\fixed"

:: 只修空白查询，先看计划
python mdfix.py fix "D:\dicts" --mode blank --dry-run

:: 校验已有词典（不写出）
python mdfix.py audit "D:\fixed"

:: 词典瘦身（输出到旁边的 <词典名>_slim）
python mdfix.py slim "D:\fixed\旺文社古語辞典"

:: 词典瘦身（原地修改源目录，谨慎使用）
python mdfix.py slim "D:\fixed\旺文社古語辞典" --in-place

:: 生成无音频版本（输出到旁边的 <词典名>_无音频）
python mdfix.py noaudio "D:\fixed\旺文社古語辞典"

:: 按 MDX 头部 Title 重命名词典文件夹与配套文件（先看计划）
python mdfix.py rename "D:\fixed" --dry-run

:: 执行重命名并输出对照表
python mdfix.py rename "D:\fixed" --report "D:\fixed\rename_map.csv"

:: 规范化 MDD 头（输出到旁边的 <词典名>_mdd；或加 --in-place）
python mdfix.py mdd-normalize "D:\fixed\（アルク）どんなときどう使う日本語表現文型辞典［新装版］"

:: 校验并把缺失资源、缺失 entry 目标、非标准 MDD 头导出为 CSV
python mdfix.py audit --strict "D:\fixed" --report-csv "D:\audit_missing.csv"

:: 修复时导出被转为纯文本的缺失链接/缺失资源报告
python mdfix.py fix "D:\dicts" --mode full --out "D:\fixed" --report-csv "D:\fix_report.csv"
```

## 修复模式

| 模式 | 名称 | 处理内容 |
|---|---|---|
| `full` | 全面修复（推荐） | 去重/丢 JS 占位、内部链接改写为 GoldenDict/MDict/EBWin4 兼容的 `entry://`、恢复占位词、清理脚本/工具栏、CSS/资源 |
| `index` | 修索引 | 去重/丢占位、内部链接改写为兼容 `entry://`、恢复占位词；保留原页面脚本与样式 |
| `blank` | 修空白 | 只去重并丢弃 JS 搜索占位，正文 HTML 原样保留 |
| `links` | 仅修内部链接 | 去重后把 `entry://` 跳转改写为兼容 `entry://` 链接 |
| `css` | 仅修样式 | 去重后清理脚本、工具栏和 `shortcut.css` 引用 |
| `audit` | 仅校验 | 只检查，不写出 |

详细说明见 [docs/MODES.md](docs/MODES.md)。

### 内部链接方案（跨阅读器）

内部跳转不再使用 EBWin4 专用的 `/word/` 伪协议，而是使用标准 MDict `entry://`：

- 安全目标直接写原始词条（仅用命名实体转义 `& " < >`，不做百分号编码）：EBWin4 的 `bword` 不进行百分号解码，GoldenDict/MDict 则按标准 `entry://` 处理；
- 含 `'`、`#`、`?`、`%`、`\` 等会破坏某一阅读器解析的极少数目标，使用近似全角字符的安全别名键（如 `Adam's apple → Adam’s apple`）并通过 `@@@LINK=` 指向原正文；超长目标回退为 `mk-ref-<hash>`。

### 输出目录

默认输出到被修复词典目录旁：

```text
...\词典目录\词典.mdx
        ↓
...\词典目录_fixed\词典.mdx
```

同一目录有多本 `.mdx` 时，输出目录会附加词干，例如 `...\词典目录_词干_fixed\`。使用 `--out` 时，每本词典输出到该根目录下的 `<词典目录名>_fixed\`。

已存在的输出目录默认跳过；加 `--overwrite` 覆盖。`--dry-run` 只打印计划。

## 词典瘦身（slim）

```bat
python mdfix.py slim "D:\fixed\旺文社古語辞典"
python mdfix.py slim "D:\fixed" --out "D:\slimmed"
python mdfix.py slim "D:\fixed\旺文社古語辞典" --in-place
```

处理内容（不改动任何正文/图片/音频/字体）：

1. 删除所有条目均为 `.js` 的数字分卷（如 `.1.mdd` / `.2.mdd` / `.3.mdd`）；
2. 从主 `<词典名>.mdd`（以及任何混有 `.js` 的保留分卷）中剔除全部 `.js` 条目并重新打包，逐个保留资源做 MD5 校验；
3. 把剩余数字分卷重编号为连续的 `.1.mdd`、`.2.mdd` …（MDict 阅读器按顺序加载分卷）。

默认输出到 `<词典名>_slim`；`--in-place` 原地删除/重打包源目录。支持 `--dry-run` 查看计划、`--overwrite` 覆盖已有输出目录。

## 无音频版本（noaudio）

```bat
python mdfix.py noaudio "D:\fixed\大辞泉"
python mdfix.py noaudio "D:\fixed" --out "D:\noaudio"
```

生成 `<词典名>_无音频` 目录：

1. 移除 MDX 中的 `sound://` 音频 `<a>` 链接、音频停止/播放占位控件（其他记录逐字节保留）；
2. 跳过纯音频 MDD 分卷（或从混有音频的分卷中剔除音频条目），剩余数字分卷连续重编号；
3. 同目录其他文件（MDX、CSS、图标、settings 等）硬链接或复制，并额外生成 `<输出目录名>.css` 兼容 EBWin4 按目录名加载的词典个别 CSS。

可用 `--out`、`--overwrite`、`--dry-run`。

## 兼容扩展（非 MONOKAKIDO / 边界问题）

工具不再只适用于 MONOKAKIDO 导出格式，以下边界问题已纳入处理：

1. **正文识别与多条正文保留**：除 `@@@LINK=`、JS 搜索占位（`data-mk-search-query` / `data-mk-search-route`）和动态搜索启动器外，所有记录都按正文处理，不再要求固定 `shortcut.css` 前缀。同一 key 有多条正文时用 `<hr class="mdxfix-multi-article-sep"/>` 拼接保留，不丢弃额外正文。
2. **别名保护**：检测候选正文为空但存在别名，或别名缺失比例异常（超过 50% 且至少 10 个）时直接报错中止，不再静默删除全部别名；`blank` 等模式也不会写出丢失全部别名的结果。
3. **CSS 保留与回退**：源目录缺少 `style.css` 时，自动回退读取 `<stem>.css`、正文 `<link href="*.css">` 引用的本地 CSS 或目录内已有 CSS，写入 `style.css` 与 `<stem>.css`；不会用空内容覆盖非空源 CSS。`fix` 默认保留目录内全部 `.css`，也可用 `--css-extra 文件名...` 额外合并。生成结果页但源缺少 `search-result-lists.css` 时自动写出最小兜底样式。
4. **MDD 头规范化**：发现 `Encrypted` 不是 `No`/`0` 的 MDD（如 アルク词典的 `Encrypted="2"` 导致 EBWin4 崩溃）时，`fix` 会自动重打包为标准头；也可单独使用 `mdd-normalize`；`slim`/`noaudio` 重打包时同样规范化；`audit` 报告 `mdd_hdr` 并在 CSV 中列出。
5. **`file://` 资源路径**：`src="file://images/..."` 等改写成相对路径 `images/...`，`audit` 也按同样规则归一化，避免误报缺失资源。
6. **链接目标恢复**：查询侧在精确匹配失败后尝试去除连字符/空格/中点等的紧凑匹配（例如 `entry://육십-갑자` → 键 `육십갑자`）；`entry://#fragment` 改写为同页锚点 `#fragment`；确实找不到目标的链接转为不可点击文本并记录到 `fix --report-csv` 的 `neutralized_entry_target` 行。
7. **审计增强**：`validate` 沿别名链追踪目标，不再把可解析的链式别名误报为 `alias_miss`；`audit --report-csv` 输出缺失资源（含引用次数）、缺失 `entry` 目标和非标准 MDD 头；`fix --report-csv` 输出被转为纯文本的缺失链接与缺失资源。
8. **缺失资源无法补回**：MDD 内不存在的附录/外字等资源（如 SKJ2 的 17 项）无法凭空生成，用 `audit --report-csv` 导出清单后需从原始数据源补齐。

## 词典重命名（rename）

```bat
python mdfix.py rename "D:\fixed"
python mdfix.py rename "D:\fixed\OKG11.J_fixed" --dry-run
python mdfix.py rename "D:\fixed" --report "D:\rename_map.csv"
```

`rename` 沿用此前 109 本词典重命名的做法：读取 MDX 头部 `Title` 作为词典原名，并同步重命名目录与配套文件。

- **目录 + 文件一起改**：目录改为词典原名；`<旧词干>.mdx`、`.mdd`、`.1.mdd`、`.css`、`.png` 等所有同词干文件同步改名，`style.css`、`settings.ini` 等共享文件不动。
- **非法字符替换**：Windows 不允许的 `\ / : * ? " < > |` 转为全角近似字符；控制字符删除、连续空白合并、首尾空格与点去除；`CON` 等保留名加 `_` 前缀；名称最长 120 字符。
- **重复词典名**：同一批中出现相同 `Title` 时，用旧目录名中 `--` 之前的部分作为标签，生成 `标题（标签）`（如 `西和中辞典（Espanol）`）。
- **变体后缀**：`<旧名>_fixed` 的 `_fixed` 去掉；`<旧名>_slim` / `<旧名>_无音频` 保留 `_slim` / `_无音频` 后缀，并同步改名 `<目录名>.css` 兼容镜像。
- **MDX 内 CSS 引用同步**：如果 `<旧词干>.css` 随重命名改成了 `<新词干>.css`，会同步改写 MDX 正文中的 `<link ... href="<旧词干>.css">`，避免重命名后样式失效；报告 `mdx_css_refs` 列记录改写数量。
- **幂等与安全**：已经是词典原名（包括已加 `（标签）` 的名称）的目录再次运行会跳过；目录已有多个 `.mdx`、目标目录/文件已存在或重命名冲突时报错并保持原状，不覆盖已有文件。

可用 `--dry-run` 只查看计划，`--report FILE` 导出 UTF-8-SIG 对照 CSV。

## 校验

`fix` 默认在转换后运行结构校验 + MDD 资源引用检查，输出类似：

```text
records=... articles=... aliases=... dup=0 alias_miss=0 href_miss=0 unsafe_href=0 word_href=0 mk_link=0 mdd_js=0 res_miss=0
```

`audit` 也可以单独校验原词典或修复后的词典：

```bat
python mdfix.py audit "D:\dicts\旺文社古語辞典\旺文社古語辞典.mdx"
python mdfix.py audit --strict "D:\fixed\旺文社古語辞典"
```

`--strict` 按 `full` 模式标准额外检查悬空/不安全 `entry://`、遗留 `/word/`、`mk-link` 链接。

## 仓库结构

```text
mdfix.py              CLI 启动器（python mdfix.py）
mdxfix/               核心包：
  converter.py        读取、去重、链接重写、占位恢复、写 MDX/MDD 配套
  links.py            跨阅读器 entry:// 链接规则与安全别名
  validator.py        结构校验（重复 key、别名、href、残留标记）
  audit.py            结构校验 + MDD 资源引用检查
  mdd.py              MDD 发现、分类、重打包、写 MDD
  slim.py             词典瘦身（删除纯 JS 分卷、剔除 .js、重编号）
  noaudio.py          无音频版本生成
  mddnorm.py          MDD 头规范化（Encrypted 非标准头重打包）
  rename.py           按 MDX Title 重命名词典目录与配套文件
  discovery.py        递归发现 .mdx、输出目录命名
  modes.py            修复模式预设
  cli.py              交互向导与 fix / audit / slim / noaudio / mdd-normalize / rename / modes 子命令
convert.py            兼容旧用法的薄壳
validate.py           兼容旧用法的薄壳
scripts/collection/   历史批量/后处理脚本
tools/analysis/       勘查与分析脚本
tools/ebwin4/         可选的 EBWin4/EBLibCLR 验证工具
docs/                 架构、模式、EBWin4 使用与历史修复记录
tests/                单元测试与可选真实词典冒烟测试
```

## 开发与测试

```bat
python -m unittest discover -s tests -v
```

真实词典冒烟测试（可选）：

```bat
set MDFIX_TEST_MDX=..\Japanese dictionaries\Thesaurus\BUREIGO.J\BUREIGO.J.mdx
python -m unittest tests.smoke_real -v
```

## EBWin4 / GoldenDict 使用

1. 关闭阅读器。
2. EBWin4：`ファイル(F)` → `辞書の追加`，选择修复后目录中的 `.mdx`。
3. 如需让 EBWin4 显示词典原名，先运行 `python mdfix.py rename "D:\fixed"`，目录和 `<词典名>.mdx`/`.mdd`/`.css` 会一起改成 MDX `Title`。
4. 确保 `style.css`、`search-result-lists.css`、`<词典名>.css` 和所有 `.mdd` 与 `.mdx` 同目录。
5. 若列表里还有旧的代码名条目，删除后重新添加。

更多说明见 [docs/EBWIN4.md](docs/EBWIN4.md)。

## 已知限制

- 原 MONOKAKIDO 的动态全文/例句搜索没有完整移植；能静态恢复的已转为别名或结果页。
- 竖排 JS 被移除后，部分竖排词典可能显示为横排。
- 少量非 ASCII 锚点保持原样，个别可能定位不到。
- 含 `' # ? % \` 等特殊字符的极少链接使用近似全角别名，检索框/标题会显示近似字符（正文一致）。
- EBWin4 的 EBLibCLR 在某些图片/音频条目上调用 `GetText()` 会崩溃；验证脚本只做打开和精确检索，不读取正文。
- 同一 key 的多条不同正文目前采用分隔符拼接保留（不拆成独立子词条）；需要拆分时可后续扩展。
- MDD 中本来就不存在的资源（附录页、外字图片等）无法生成，需从原始数据源补齐；用 `audit --report-csv` 获取缺失清单。
- 真正使用密钥加密内容的 MDD 不在支持范围；当前只重打包可正常读取条目的非标准 `Encrypted` 头。
