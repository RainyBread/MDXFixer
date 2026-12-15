# mdict3 词典修复 — fixtool 功能局限记录

- 日期：2026-12-15
- 目标目录：`E:\MyStorage\JapaneseDicts\mdict3\`
- 输出目录：`E:\MyStorage\JapaneseDicts\mdict3\fixed\`
- 依据：`_fixtools/README.md` 以及 `mdfix.py` 的 `audit / fix / rename / slim / noaudio` 子命令

本次按要求使用 fixtool 对 5 本词典做了严格校验（`audit --strict`）、`fix` 试运行、
`rename`、`slim --dry-run`、`noaudio --dry-run`，并用 `tools/ebwin4/eblib_query.ps1`
做了 EBWin4 EBLibCLR 打开/检索验证。

**结论：mdict3 下 5 本词典均不是 MONOKAKIDO 导出格式，`mdfix.py fix` 的所有写出模式
都会严重破坏数据（丢弃全部 `@@@LINK` 别名、不处理正文、把词典 CSS 覆盖为 0 字节），
因此没有采用 `fix` 的输出。仅 `rename`（重命名）与只读检查类功能可用。**
所有未能用 fixtool 修复的问题按编号记录在本目录，对应问题暂时跳过。

## fixed/ 当前状态

`fixed/` 中的词典是原词典的逐字节副本（已校验 MD5 一致）；其中两本已知“待命名”的词典
用 `mdfix.py rename` 按 MDX 头部 `Title` 重命名了目录与配套文件，其余三本保持原名。

| 原目录 | MDX Title | 已知问题 | fixtool 检查发现 | fixed/ 结果 | 限制文档 |
|---|---|---|---|---|---|
| `Korean.JKR` | 小学館 日韓辞典 | 目录/文件待命名 | dup=2030（1992 个多目标链接键、38 个 A+L 等） | **已重命名**为 `fixed/小学館 日韓辞典/`；内容与源一致（正文 `<link href="Korean.JKR.css">` 未随重命名更新，见 09） | 01, 02, 05, 09 |
| `SKJ2` | 小学館 韓日辞典 | 目录/文件待命名 | dup=9436（15,906 条额外正文记录）、href_miss=5611、res_miss=17（另有 6167 个音频资源齐全） | **已重命名**为 `fixed/小学館 韓日辞典/`；内容与源一致 | 01, 02, 05, 06, 07 |
| `小学館 数え方の辞典` | 数え方の辞典 | EBWin4 索引跳转显示为 `%`，跳转失败 | dup=543、href_miss=2123（2117 个百分号编码链接 + 6 个 `entry://#index`）、unsafe_href=2117；`fix` 不可用 | 原样副本 `fixed/小学館 数え方の辞典/`（未重命名以保留 `Kazoekata.css` 引用） | 01, 02, 05, 07 |
| `東京堂 表現類語辞典` | 表現類語辞典 | EBWin4 索引跳转显示为 `%`，跳转失败 | href_miss=10614、unsafe_href=10614，全部为百分号编码 `entry://`；dup=0；`fix` 不可用 | 原样副本 `fixed/東京堂 表現類語辞典/` | 01, 02, 09 |
| `（アルク）どんなときどう使う日本語表現文型辞典［新装版］` | どんなときどう使う日本語表現文型辞典［新装版］ | EBWin4 读取失败；图片加载效果差 | root cause 为 MDD 头 `Encrypted="2"` 导致 EBWin4 打开崩溃；38 个图片引用使用 `file://images/...`；dup=6；audit 的 alias_miss=140 为别名链误报 | 原样副本 `fixed/（アルク）…/`（问题未修复，见 03/04） | 01, 02, 03, 04, 05, 08 |

## fixtool 功能使用记录

| 功能 | 命令/对象 | 结果 |
|---|---|---|
| 严格校验 | `python mdfix.py audit --strict <mdict3>`（原目录与 fixed 各一次） | 5 本均报 `!!`，发现问题见上表；详见各限制文档 |
| 全面修复 | `python mdfix.py fix --mode full --out <临时目录> <每本>` | **全部失败/破坏数据**，仅做试运行，未放入 fixed；见 01、02 |
| 仅修空白 | `python mdfix.py fix --mode blank --out <临时目录> 東京堂…` | 同样删除 11,631 条别名且 CLI 报“成功”；见 01 |
| 重命名 | `python mdfix.py rename --dry-run <mdict3>`；`rename fixed/Korean.JKR fixed/SKJ2` | 5 本 dry-run 均解析出 Title；实际重命名 Korean.JKR、SKJ2 成功，EBWin4 可打开并显示新词典名 |
| 词典瘦身 | `python mdfix.py slim --dry-run <每本>` | 5 本 MDD 中 `.js` 条目均为 0、无纯 JS 分卷 → 无操作 |
| 无音频版本 | `python mdfix.py noaudio --dry-run <每本>` | 仅 SKJ2 含音频（6179 条记录、6180 个 `sound://` 锚点，6167 个 aac 在主 `.mdd` 中）；其余 4 本为 0。未生成 `_无音频` 变体（不在本次要求内） |
| EBWin4 验证 | `tools/ebwin4/eblib_query.ps1`（不带 `-ExecutionPolicy Bypass` 直接调用） | Korean.JKR/SKJ2/数え方/表現類語原版及重命名版均可打开检索；アルク带原 MDD 时进程退出码 127 |

## 限制文档索引

1. [01-fix-article-detection-non-monokakido.md](01-fix-article-detection-non-monokakido.md)
   — `fix` 只识别 MONOKAKIDO 前缀正文，非 MONOKAKIDO 词典会被删除全部别名且正文不被处理
2. [02-css-style-missing-overwrite.md](02-css-style-missing-overwrite.md)
   — 缺少 `style.css` 时 `<词典名>.css` 被覆盖为 0 字节
3. [03-mdd-header-encrypted-ebwin4-crash.md](03-mdd-header-encrypted-ebwin4-crash.md)
   — アルク MDD 头部 `Encrypted="2"` 导致 EBWin4 读取失败，CLI 无重建/规范化 MDD 头功能
4. [04-file-scheme-image-paths.md](04-file-scheme-image-paths.md)
   — `file://images/...` 资源路径不会被 audit 归一化或被 fix 改写（アルク图片）
5. [05-duplicate-keys-multi-article.md](05-duplicate-keys-multi-article.md)
   — 重复键中的多条不同正文会被丢弃，无合并/拆分功能
6. [06-missing-resources-not-repairable.md](06-missing-resources-not-repairable.md)
   — 缺失 MDD 资源只能检测不能补回（SKJ2 附录/外字）
7. [07-missing-entry-link-targets.md](07-missing-entry-link-targets.md)
   — 缺失/残缺 `entry://` 目标无法恢复（SKJ2 连字符差异、数え方 6 个 `entry://#index`）
8. [08-audit-alias-chain-false-positive.md](08-audit-alias-chain-false-positive.md)
   — audit 未解析别名链，把可解析的 140 条链式别名误报为 `alias_miss`
9. [09-rename-mdx-css-reference.md](09-rename-mdx-css-reference.md)
   — rename 重命名 `<旧词干>.css` 但不改写 MDX 正文中的 `<link href="<旧词干>.css">`
10. [10-cross-reader-compatibility.md](10-cross-reader-compatibility.md)
   — 修复后 5 本的 EBWin4 / GoldenDict / MDict 兼容性检查（外置 CSS 未入 MDD 的风险与结论）


## 工具扩展状态（mdfix 0.5.0）

针对上述 9 项限制，`_fixtools` 已扩展以下能力：

| 编号 | 状态 | 对应改动 |
|---|---|---|
| 01 | 已解决 | 正文识别改为非别名/非占位即正文；别名丢失保护（正文为空或缺失比例异常时中止）；`blank` 不再损坏别名 |
| 02 | 已解决 | 缺少 `style.css` 时回退 `<stem>.css`/正文引用 CSS；不再用空内容覆盖非空源 CSS；`--css-extra` |
| 03 | 已解决 | 新增 `mdd-normalize`；`fix` 自动规范化非标准头；`slim`/`noaudio` 重打包时同步规范化；`audit` 输出 `mdd_hdr` |
| 04 | 已解决 | `file://images/...` 在 `fix` 中改写为 `images/...`；`audit` 归一化后比对 MDD 资源 |
| 05 | 已解决（保留内容） | 同一 key 多条正文用 `<hr class="mdxfix-multi-article-sep"/>` 合并保留，不丢弃 |
| 06 | 部分解决 | 新增 `audit --report-csv` 导出缺失资源清单及引用次数；缺失的实际资源仍需原始数据源补齐 |
| 07 | 已解决 | 查询侧紧凑匹配（去连字符/空格等）；`entry://#fragment` 转同页锚点；`fix --report-csv` 记录被转纯文本的缺失目标 |
| 08 | 已解决 | `validator` 沿别名链追踪，链式别名不再误报 `alias_miss`，输出 `alias_chains_resolved` |
| 09 | 已解决 | `rename` 在改名 `<旧词干>.css` 时同步改写 MDX 中 `<link href="<旧词干>.css">` |

## 重新修复结果（mdfix 0.5.0，2026-12-15）

已按 README 推荐流程重新执行 `fix --mode full --out fixed` + `rename fixed` + `audit --strict`，
并用 EBWin4 EBLibCLR 验证打开与检索。产物位于 `mdict3/fixed/`，名称均按 MDX `Title`：

| fixed/ 目录 | 处理结果 | 严格审计 |
|---|---|---|
| `どんなときどう使う日本語表現文型辞典［新装版］` | 脚本清理（1170 处）、`file://images/`→`images/`（51 处）、`entry://` 链接保持/恢复、6 个重复键处理（4 个多 `@@@LINK` 键生成结果页，2 个保留正文）、MDD 头规范化（`Encrypted="2"`→`No`，56 条目 MD5 校验）、928 别名保留、140 条链式别名解析 | ok（dup=0 alias_miss=0 href_miss=0 res_miss=0 mdd_hdr=0） |
| `小学館 日韓辞典` | 正文识别、2030 重复键处理（1983 个多目标链接键→静态结果页，其余保留正文/去重）、35898 别名保留、CSS `<link>` 随 rename 改写（23577 处） | ok（dup=0 alias_miss=0 href_miss=0 res_miss=0） |
| `小学館 韓日辞典` | 9436 个重复键的多条正文以 `<hr class="mdxfix-multi-article-sep"/>` 合并保留（15,906 条额外正文）；5606 处连字符差异链接紧凑匹配恢复、5 处真缺失目标转为纯文本并写入报告；CSS 回退保留 | `res_miss=17`（见 06，唯一遗留） |
| `数え方の辞典` | 2117 处百分号编码链接改写为原始 `entry://`（含 8 个 `?` 目标转为全角别名 39 处）、6 处 `entry://#index`→`#index`、130 个多正文键合并、411 个多目标链接键→结果页、10037 别名保留、CSS `<link>` 随 rename 改写（5107 处） | ok（dup=0 alias_miss=0 href_miss=0 unsafe_href=0 res_miss=0） |
| `表現類語辞典` | 10614 处百分号编码 `entry://` 全部改写为原始目标、11631 别名保留、CSS 保留 | ok（dup=0 alias_miss=0 href_miss=0 unsafe_href=0 res_miss=0） |

- `小学館 韓日辞典` 仍是 `!!`：17 个缺失资源（6116 处引用）在源 MDD 中不存在，无法凭空
  生成；清单已导出到 `mdict3_audit_report.csv` / `mdict3_fix_report.csv`，需从原始数据源补齐。
- 其余报告：`mdict3_rename_map.csv`（重命名与 CSS 链接改写数量）、`mdict3_fix_report.csv`
  （20 行缺失资源 + 4 行被转纯文本的缺失 entry 目标）、`mdict3_audit_report.csv`（17 行）。
- 另见 03 文档末尾的根因复核补充（EBWin4 读取失败还与原文件名词干过长有关，rename 到 Title 后消除）。
