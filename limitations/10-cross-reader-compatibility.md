# 10 跨阅读器兼容性检查（EBWin4 / GoldenDict / MDict）

- 日期：2026-12-15
- 对象：`mdict3/fixed/` 下 5 本修复后词典
- 方法：
  - **EBWin4**：`tools/ebwin4/eblib_query.ps1`（EBLibCLR 后台无窗口）打开、精确检索、代表性条目 `GetText()`；
  - **GoldenDict**：本机安装为 `D:\MySoftware\GoldenDict-ng`，仅 GUI、无命令行查询/无 offscreen 平台插件；按要求未启动实机窗口，改为 MDX/MDD 格式与 GoldenDict-ng 资源处理特征静态检查；
  - **MDict**：本机未找到 MDict 可执行文件，无法实机验证；按标准 MDX 2.0 / MDD 格式规范做静态检查；
  - **通用结构检查**：`mdict-utils` 全量读取、UTF-8 严格解码、键排序、别名解析、MDD 资源匹配、CSS 引用检查。

## 结论摘要

| 阅读器 | 打开/检索/正文 | 内部链接/别名 | 图片/音频等 MDD 资源 | 样式（CSS） |
|---|---|---|---|---|
| **EBWin4** | ✅ 实测 5/5 通过（含 `GetText` 代表性条目） | ✅ 原始 Unicode `entry://`、`@@@LINK=`、`sound://` 均正常 | ✅ 4 本齐全；⚠️ SKJ2 缺 17 项源资源 | ✅ 外置 CSS 与 MDX 同目录配对，EBWin4 支持外置 CSS |
| **GoldenDict** | ✅ 格式/检索结构兼容（未实机启动 GUI） | ✅ 标准 `entry://`、`@@@LINK=`、`sound://`（GoldenDict-ng 二进制定位到对应解析规则） | ✅ 4 本齐全；⚠️ SKJ2 缺 17 项源资源 | ⚠️ **不足**：CSS 全部是 MDX 同目录外置文件，MDD 内无 CSS 条目；GoldenDict 将相对资源重写为 `bres://<词典>/<路径>` 并经 MDD 资源请求读取，外置 CSS 预计不生效；SKJ2 正文甚至没有 `<link>` 标签；`数え方の辞典`/`表現類語辞典` 无 MDD |
| **MDict** | ✅ 标准 MDX 2.0 UTF-8 格式兼容（未安装，未实机） | ✅ 标准 `entry://`/`@@@LINK=`/`sound://` 均为 MDict 标准语法 | ✅ 4 本齐全；⚠️ SKJ2 缺 17 项源资源 | ⚠️ **不足**：同 GoldenDict，CSS 未打入 MDD，MDict 可能无法加载外置样式 |

**总体**：内容、检索、内部跳转与资源方面，4 本完全兼容三阅读器格式；`小学館 韓日辞典`（原 SKJ2）在
所有阅读器都仍受 17 项源缺失资源影响（见 06）。**样式方面目前仅对 EBWin4 完整兼容；在
GoldenDict/MDict 下样式不保证生效**，需要把 CSS 打包进 MDD 或使用阅读器自定义 CSS。

## 静态检查明细（修复后 5 本）

| 词典 | MDX 记录/唯一键 | 别名缺失 | 非法 UTF-8/NUL | 键排序逆序 | entry 链接 | MDD 条目 | 外置 CSS / MDD 内 CSS |
|---|---:|---:|---:|---:|---|---:|---|
| どんなときどう使う日本語表現文型辞典［新装版］ | 2103 / 2103 | 0 | 0 / 0 | 0 | 3841 处，缺 0，百分号编码 0，不安全字符 0 | 56（图片，Encrypted=No） | `biaoxianwenxing.css`、`style.css`、`search-result-lists.css`、`<词典名>.css` / MDD 内 0 |
| 小学館 日韓辞典 | 61437 / 61437 | 0 | 0 / 0 | 0 | 6281 处，缺 0，百分号编码 0，不安全字符 0 | 2（附录 PNG） | `小学館 日韓辞典.css`、`style.css`、`search-result-lists.css` / MDD 内 0 |
| 小学館 韓日辞典 | 82866 / 82866 | 0 | 0 / 0 | 0 | 17997 处，缺 0，百分号编码 0，不安全字符 0；`sound://` 6180 处（6167 个 aac 全部在 MDD） | 105160（含 6167 aac、154 png、98839 未引用 xml） | `小学館 韓日辞典.css`、`style.css`；**正文无 `<link>`** / MDD 内 0 |
| 数え方の辞典 | 15422 / 15422 | 0 | 0 / 0 | 0 | 3141 处，缺 0，百分号编码 0，不安全字符 0 | 无 MDD | `数え方の辞典.css`、`style.css`、`search-result-lists.css` / 无 MDD |
| 表現類語辞典 | 14150 / 14150 | 0 | 0 / 0 | 0 | 10614 处，缺 0，百分号编码 0，不安全字符 0 | 无 MDD | `表現類語辞典.css`、`style.css` / 无 MDD |

补充：
- 5 本 MDX 头部均为标准 `GeneratedByEngineVersion="2.0" Encoding="UTF-8" Format="Html"`，
  所有 MDD 头部均为 `Encrypted="No"`；MDD 键均以 `\` 开头、有序。
- 链接目标含空格的情况：日韓辞典 7 处、韓日辞典 157 处、数え方の辞典 66 处（均已确认目标键存在，
  GoldenDict-ng 的 `entry://` 匹配正则支持带空格目标）。
- 修复后所有 `entry://` 链接均为原始 Unicode（0 个百分号编码、0 个不安全字符）；
  含 `' # ? % \` 的目标已转为全角安全别名并由 `@@@LINK=` 指向正文，5 本 `alias_missing=0`。
- `file://` 路径已清零（アルク 51 处已改为 `images/...`，并与 MDD `\images\...` 逐一匹配）。
- EBWin4 `GetText()` 抽查（无窗口）均成功返回正文：アルク `index`/`ことには`（结果页）、
  日韓辞典 `110番`、韓日辞典 `가경`（合并后 3 段正文都在）、数え方 `あめ【雨】`（2 张卡片都在）、
  表現類語 `あい`；返回 HTML 中的 `entry://` 目标均可检索。

## 剩余问题与建议

1. **GoldenDict / MDict 样式兼容（fixtool 当前无功能）**：`fix` 输出的 CSS 全部放在 MDX 同目录
   （`style.css`、`<词典名>.css` 及原 CSS），没有写入 MDD。EBWin4 会加载同目录外置 CSS，
   但 GoldenDict/MDict 的 MDict 资源机制通常只从 MDD 取资源；`SKJ2` 的正文本身没有
   `<link rel="stylesheet">`，只依赖 EBWin4 的 `<词典名>.css` 约定，因此在 GoldenDict/MDict
   中连样式引用都没有。建议 fixtool 增加“把外部 CSS 注入主 MDD（如 `\style.css`、
   `\<词典名>.css`）”的步骤，或生成内嵌 `<style>`；临时可在 GoldenDict 里配置词典自定义 CSS。
2. **`小学館 韓日辞典` 17 项缺失资源**：3 个 appendix HTML + 14 个 gaiji 外字，共 6116 处引用，
   属于源 MDD 数据缺失，三阅读器均无法显示（见 06 与 `mdict3_audit_report.csv`）。
3. **实机验证范围**：按“后台静默测试、不启动 GoldenDict 窗口”的要求，GoldenDict 未做 GUI
   实测；MDict 未安装。若需要，可在关闭/隔离用户配置后做一次 GUI 抽查，重点验证外置 CSS 是否被加载。
