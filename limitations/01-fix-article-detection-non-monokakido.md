# 01 `fix` 不识别非 MONOKAKIDO 正文记录，导致别名全部丢失、正文不被处理

## 问题

`mdxfix/converter.py` 只用固定前缀判断“正文记录”：

- `mdxfix/converter.py:37`：`ART_PREFIX = b'<link rel="stylesheet" href="monokakido-search/shortcut.css"'`
- `mdxfix/converter.py:130`：`kind(v)` 仅当记录以 `ART_PREFIX` 开头才返回 `article`。

mdict3 的 5 本词典均不是 MONOKAKIDO 导出格式，正文开头各不相同：

| 词典 | 正文记录开头 |
|---|---|
| `Korean.JKR` | `<link rel="stylesheet" type="text/css" href="Korean.JKR.css">` |
| `SKJ2` | `<Contents><entry-index xmlns="" id="index"/>…` |
| `小学館 数え方の辞典` | `<link rel="stylesheet" href="Kazoekata.css">` |
| `東京堂 表現類語辞典` | `<link rel="stylesheet" type="text/css" href="表現類語辞典.css">` |
| `（アルク）…表現文型辞典［新装版］` | `<link xmlns="http://www.w3.org/1999/xhtml" href="biaoxianwenxing.css" rel="stylesheet" type="text/css" />…` |

因此它们全部被归为 `other`：

1. `choose_records()` 中 `article_keys` 为空；重名键的 `other` 记录只保留第一条（`converter.py:215`，且不记统计）。
2. `resolve_aliases()`（`converter.py:230`）发现所有 `@@@LINK` 目标都不在 `article_keys` 中，
   **把全部别名（含多目标链接键）当成悬空别名删除**。
3. `transform_article()` / `transform()` 不会执行：`<script>` 不清理、`entry://` 百分号编码不重写、
   工具栏/模板不清理、占位词不恢复。
4. 多目标链接 `multi_links` 的 `resolve_target()` 均返回 `None`，结果页也不会生成。
5. `fix` 的分支判定（`target == final` 等）全部跳过，输出只剩被截断的 `other` 正文。

`blank`/`css`/`links`/`index` 模式都复用同一套 `choose_records()` + `resolve_aliases()`，
所以所有写出模式都有同样问题。

## 复现与证据

在临时输出目录对所有 5 本执行 `python mdfix.py fix --mode full --out <tmp> <词典>`：

| 词典 | 原始记录 / 别名 | fix 后记录 / 别名 | 其他现象 |
|---|---|---|---|
| `東京堂 表現類語辞典` | 14150 条 / 11631 个别名 | **2519 条 / 0 别名** | `alias_missing_target: 11631`；校验仍 `href_miss=10614 unsafe_href=10614`；`表現類語辞典.css` 变为 0 字节 |
| `小学館 数え方の辞典` | 16158 条 / 10442 个别名 | **4972 条 / 0 别名** | `alias_missing_target: 10030`；`multi_link_keys: 412` 全部 `multi_link_missing: 412`；校验仍 `href_miss=2017` |
| `Korean.JKR` | 64223 条 / 37928 个别名 | **23509 条 / 0 别名** | `alias_missing_target: 35936`；`multi_link_keys: 1992` 全部 missing；另有 47 个与 `@@@LINK` 同键的正文键被丢弃（23556→23509） |
| `（アルク）…` | 2109 条 / 938 条 link 记录 | **1169 条 / 0 别名** | `alias_missing_target: 930`；`multi_link_missing: 4`；脚本/正文未处理；校验 `href_miss=1847`（链接目标别名被删） |
| `SKJ2` | 98772 条正文 / 82866 个唯一键 | **82866 条** | 9436 个重复键的另外 **15906 条正文记录被静默丢弃**；链接/脚本未处理 |

`blank` 模式试运行 `東京堂 表現類語辞典` 同样输出 `records=2519 aliases=0`，但 CLI 报
“完成：成功 1，异常/警告 0”。原因是 `mdxfix/cli.py:50` 的 `_bad()` 在 `blank` 模式下不检查
别名数量或别名丢失；校验结果里 `aliases=0`、`alias_miss=0`，看起来“通过”，实际 11631 个
检索键全部丢失。

## 影响词典与跳过的问题

- 全部 5 本字典的 `fix` 修复（包括已知的 `数え方の辞典` / `東京堂 表現類語辞典` 的百分号
  编码 `entry://` 跳转问题、アルク的脚本/链接清理、SKJ2/Korean 的重复键与链接整理）都被
  此限制阻塞，按用户要求**暂时跳过**，未把 `fix` 的破坏性输出放入 `fixed/`。
- 现有 `fixed/` 只包含原样副本与已成功完成的 `rename` 重命名（见 `README.md`）。

## 建议

1. 正文识别不要依赖 `monokakido-search/shortcut.css` 前缀：所有非 `@@@LINK=`、非搜索占位
   （`data-mk-search-query` / `data-mk-search-route`）的记录都应按正文处理，或提供按格式探测
   的 `article` 判定；至少支持 `<Contents>`、`<link ... href="*.css">`、`<link xmlns=...>` 等。
2. `resolve_aliases()` 增加保护：当 `article_keys` 为空或别名缺失比例异常高时，应报错/中止，
   而不是静默删除所有别名。
3. `_bad()` / `audit` 增加保护性指标（如原始别名数量与输出别名数量对比），避免 `blank` 模式
   在丢失全部别名时仍报告成功。
