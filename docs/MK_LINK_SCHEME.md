> **已废弃（历史记录）**：`/word/` 方案仅 EBWin4 可用，GoldenDict/MDict 不兼容。
> 现行实现已改为跨阅读器的标准 `entry://` 方案（见 `docs/ARCHITECTURE.md` 与 `mdxfix/links.py`）。
> 下文仅保留当时 `/word/` 方案的分析记录。

# mk-link 链接方案分析与修复设计

> 历史实现状态（已废弃）：方案 A 曾落地到 `mdxfix/converter.py`。`full`/`index`/`links` 模式曾输出
> `/word/<逐字节百分号编码>` 链接，正常目标不再生成 `mk-link-*`；仅超过 EBWin4 256 字符
> 查询上限的极少数目标保留 `@@@LINK` 回退别名。验证统计见
> `docs/COLLECTION_RUN.md` 的 `/word/` 试跑记录。

本文分析 `_fixed_all` 中 `mk-link-<hash>` 链接的来源与行为，并给出满足“点击链接后检索目标单词、不显示 `mk-link`”的实现方案。

验证基于：

- 109 本原始/修复后 MDX 的只读解析（`mdict-utils`）；
- `EBWin4.exe` 的 IL 分析（Mono.Cecil）；
- EBLibCLR 无窗口检索与正文读取；
- EBWin4 `writeHtml` 正则链路的等价模拟。

## 结论摘要

- `mk-link-0d690b9725b74ff5` 不是原始数据，而是 `_fixtools` 刻意生成的 ASCII 链接别名。
- 修复后的数据是自洽的：别名目标存在，`@@@LINK=` 解析后正文正确。
- 当前问题只出在 EBWin4 的检索词/标题层：它显示的是别名哈希，而不是目标词。
- 预期效果可以通过让链接直接携带“可检索的目标词”实现；EBWin4 的 `/word/` 通道已验证可用。

---

## 1. 目前实现方案

### 1.1 原始数据

原始 Monokakido MDX 中的链接是 percent-encoded 的 `entry://` 目标，并保留 `data-mk-entry-target`：

```html
<a href="entry://absorbing%20%2852%29#mk140-00052-0001"
   data-mk-entry-target="absorbing%20%2852%29#mk140-00052-0001">absorbing</a>
```

### 1.2 修复器生成

`mdxfix/converter.py` 的 `link_alias_key()`（`converter.py:274`）生成 ASCII 别名：

```text
mk-link- + BLAKE2b-64(target_key)
```

验证：

```text
BLAKE2b-64("absorbing (52)") = 0d690b9725b74ff5
```

链接被改写为：

```html
<a href="entry://mk-link-0d690b9725b74ff5#mk140-00052-0001"
   data-mk-entry-target="absorbing%20%2852%29#mk140-00052-0001">absorbing</a>
```

同时增加别名记录：

```text
mk-link-0d690b9725b74ff5 -> @@@LINK=absorbing (52)
```

该方案属于 `docs/ARCHITECTURE.md` 中描述的“ASCII 链接别名”，目的是绕开 EBWin4 对 percent-encoded 目标的查询退化。

原始数据中不存在该方案：

- 扫描 109 本原始 MDX 的键索引，`mk-link-*` 键数量为 0。

修复后 `_fixed_all` 的全量统计：

| 项目 | 数值 |
|---|---:|
| `mk-link-*` 别名记录 | 4,144,150 |
| 目标键不存在的别名 | 0 |
| 目标键长度 > 256 字符 | 0 |
| 目标键为 `mk-result-*` | 0 |

具体到 `mk-link-0d690b9725b74ff5`：

- 英日版中有 2 处 href：
  - `absorb (49)` 的交叉引用，链接文字为 `absorbing`；
  - `absorbing (52)` 自身的索引链接。
- 英韩版中同样存在。
- 目标文章 `absorbing (52)` 存在，别名链完整。

### 1.3 EBWin4 实际点击路径

`EBWin4.exe` 的 `Form1.writeHtml` 对 EBType 7（MDict）执行以下重写：

```text
href="entry://X"  ->  onclick="window.external.notify('bword',X)"
href="/word/X"    ->  onclick="window.external.notify('bword2',X)"
```

`Form1.notify` 中：

- `bword` 分支：
  - `Substring(6).Split('#')[0]`；
  - 直接调用 `DoSearch(target)`；
  - **不调用** `Uri.UnescapeDataString`。
- `bword2` 分支：
  - `Substring(7)`；
  - 如果字符串以 `%` 开头，调用 `Uri.UnescapeDataString`；
  - 再调用 `DoSearch(target)`。

`DoSearch` 调用 `SearchWord(word)` 和 `showSearchResult()`；检索框和结果列表显示的就是传入的 `word` / `GetTitle()`。

因此当前点击链路是：

```text
点击 entry://mk-link-0d690b9725b74ff5
  -> EBWin4 搜索 mk-link-0d690b9725b74ff5
  -> 检索框/标题显示 mk-link-0d690b9725b74ff5
  -> EBLibCLR 解析 @@@LINK=absorbing (52)
  -> 正文内容实际是 absorbing (52)
```

实测结果：

- `SearchWord("mk-link-0d690b9725b74ff5")` → 1 条，标题 `mk-link-0d690b9725b74ff5`；
- `SearchWord("absorbing (52)")` → 1 条，标题 `absorbing (52)`；
- 两边的 `GetTextByAddr()` 内容完全相同（5,481 字符）；
- `absorb` 与 `absorb (49)` 的内容也完全相同（27,573 字符）。

也就是说：别名解析在内容层是工作的，问题只在用户可见的检索词/标题。

### 1.4 为什么不能直接保留原始 href

EBWin4 的 `bword` 不做 percent-decode。实测：

- `SearchWord("absorbing (52)")` → 1 条；
- `SearchWord("absorbing%20%2852%29")` → 0 条。

因此原始 `entry://absorbing%20%2852%29#...` 在 EBWin4 中点击会搜不到。哈希别名是为了绕开这个问题而刻意设计，不是原始数据特性。

### 1.5 问题定位

当前方案同时满足：

- 链接可点击；
- 正文能到达目标词条；
- 别名目标无悬空。

不满足：

- EBWin4 检索框/标题显示 `mk-link-<hash>`，而不是目标词；
- 用户会把内部别名误认为一个词条。

---

## 2. 预期实现方案

### 2.1 目标链路

```text
点击链接
  -> EBWin4 对“目标词”执行检索
  -> 检索框/标题显示目标词，而不是 mk-link 哈希
  -> 正文显示目标词条
```

链接本身必须携带一个 EBWin4 可查询、可读的目标词，而不是不透明的中转键。

### 2.2 方案 A：直接携带目标键（EBWin4 专用，覆盖率 100%）

利用 EBWin4 的 `/word/` → `bword2` 路径：

```html
<a href="/word/%61%62%73%6F%72%62%69%6E%67%20%28%35%32%29">absorbing</a>
```

点击后：

```text
writeHtml 匹配 /word/(.*?)
  -> notify('bword2', 编码串)
  -> bword2 发现以 % 开头
  -> Uri.UnescapeDataString 得到 "absorbing (52)"
  -> DoSearch("absorbing (52)")
  -> 检索框/标题显示 absorbing (52)
  -> 正文显示 absorbing (52)
```

特点：

- 精确打开目标词条；
- 覆盖全部 4,144,150 个链接目标；
- 不需要 `mk-link-*` 别名；
- 检索词是目标键，例如 `absorbing (52)`，会带出词典内部的义项编号；
- `/word/` 是 EBWin4 专用伪协议，其他 MDX 阅读器不保证支持。

### 2.3 方案 B：可读别名（标准 MDX，跨阅读器）

保留 `@@@LINK` 机制，但把别名键从哈希改成可读词：

```text
absorbing -> @@@LINK=absorbing (52)
```

链接写成 `entry://absorbing`。EBWin4 检索框显示 `absorbing`，内容仍解析到 `absorbing (52)`。

特点：

- 检索词最自然，是用户看到的单词；
- 标准 MDX 阅读器只要支持 `@@@LINK` 就能工作；
- 需要为每个目标生成唯一、可读、EBWin4 安全的别名键；
- 实测 86.9% 的目标已经有一个安全可读别名可直接复用（属上限，未解决多个目标共享同一别名键的问题）；剩余 13.1% 需要生成或回退；
- 存在多义项共用同一别名、特殊字符、长度等冲突问题，工程复杂度明显高于方案 A。

### 2.4 选择建议

- 只服务 EBWin4：选方案 A，最简单、100% 覆盖、精确；
- 还要给 GoldenDict/MDict 等其他阅读器使用，且希望检索框显示纯单词：选方案 B；
- 如果只要求“不要显示 mk-link”，方案 A 已足够。

---

## 3. 解决方法

### 3.1 方案 A 的修改点

在 `_fixtools/mdxfix/converter.py` 增加统一的 href 构造器：

```python
def ebwin4_search_href(key: str) -> str:
    # EBWin4 的 bword2 只在字符串以 % 开头时才 Uri.UnescapeDataString；
    # 因此必须逐字节全编码，而不是只编码特殊字符。
    enc = "".join(f"%{b:02X}" for b in key.encode("utf-8"))
    return f'href="/word/{enc}"'
```

替换以下位置的 `entry://` + `mk-link-*`：

1. `rewrite_href()`（`converter.py:299`）
   - `final = self.resolve_target(target)` 后直接返回 `ebwin4_search_href(final)`；
   - 丢弃 `#fragment`：EBWin4 的 `bword` 本来就用 `Split('#')[0]` 丢掉片段，当前方案也没有保留锚点跳转，因此无回归。

2. `resolve_leftover_hrefs()`（`converter.py:482`）
   - 两处 `new = "entry://" + self.link_alias_key(final)` 改为 `ebwin4_search_href(final)`。

3. `result_page()`（`converter.py:555`）
   - 结果页中的单词链接改为 `ebwin4_search_href(t)`。

4. `link_alias_key()` / `add_link_aliases()`（`converter.py:274`、`converter.py:582`）
   - 链接不再使用 `mk-link-*`，可停止生成；
   - 原有用于词形变化、搜索占位的 `@@@LINK` 别名保留；
   - 已生成的 4,144,150 条 `mk-link-*` 记录可删除，也可保留不用。

### 3.2 对已生成的 `_fixed_all` 做后处理

如果不想从原始词典重转 109 本，可以扫描修复后的 MDX：

1. 读取每条 `mk-link-*` 别名记录，建立 `hash -> target key` 映射；
2. 扫描正文 HTML 中的 `href="entry://mk-link-<hash>(#...)"`；
3. 查表得到 target key，替换为 `href="/word/<逐字节UTF-8百分号编码>"`；
4. 重新写出 MDX；可选删除不再被引用的 `mk-link-*` 记录；
5. 保留 `.mdd`、CSS、图标等配套文件。

也可以直接使用修复后 HTML 中仍保留的 `data-mk-entry-target="..."`：解码后即为目标键。

### 3.3 关键实现细节

- **必须全字节编码**：`urllib.parse.quote("absorbing (52)")` 得到 `absorbing%20%2852%29`，不以 `%` 开头，`bword2` 不会 unescape，会搜不到。必须得到 `%61%62%73...`。
- `DoSearch` 对超过 256 字符的查询直接返回；实测当前 4,144,150 个目标键全部 ≤ 256 字符。
- 目标键中的 `'`、`"`、`<`、`>`、`&`、`#`、`%`、`\` 都被全编码消除，不会破坏 EBWin4 的 `onclick` JavaScript。
- 片段 `#fragment` 丢弃；当前 EBWin4 本来也不支持锚点跳转。

### 3.4 已验证的关键链路

| 验证项 | 结果 |
|---|---|
| `/word/` 正则匹配 EBWin4 `writeHtml` | 匹配成功 |
| 全编码后 `Uri.UnescapeDataString` 还原 | 成功 |
| `SearchWord("absorbing (52)")` | 1 条，标题正确 |
| `SearchWord("<H>terrific</H>")` | 1 条 |
| `SearchWord("Adam's apple")` | 1 条 |
| `SearchWord("A & E")` | 2 条（含 `A&E`，正常） |
| `SearchWord("Rainy Day Women # 12 & 35")` | 1 条 |
| `SearchWord("2%[noun]")` | 1 条 |
| 日文/反斜杠键 | 1 条 |
| `GetTextByAddr` 目标正文 | 正确 |

尚缺最后一步：EBWin4 图形界面实际点击验收。这需要生成一个临时测试 MDX；在只读约束下没有创建。

### 3.5 验收清单

1. 修复后 MDX 中不存在 `href="entry://mk-link-`；
2. 所有 `/word/` 链接解码后都能在键索引中命中；
3. 所有目标键长度 ≤ 256；
4. EBWin4 点击测试：
   - `absorb` → `absorbing` 链接：检索框应显示 `absorbing (52)`，正文为 `absorbing (52)`；
   - `Adam's apple` 等含单引号目标；
   - Oxford Learner's Thesaurus 的 `<H>...` 目标；
   - 日文目标、含 `#` / `%` 的目标；
5. 结果页中的链接同样不出现 `mk-link-*`。

### 3.6 方案 B 的落地要点

- 优先复用已有可读别名（实测 86.9% 目标具备，属上限，需处理多目标共享同一别名键的问题）；
- 无可用别名时，用目标键的 surface form 生成唯一别名；冲突时加后缀；
- 过滤 EBWin4 `bword` 敏感字符：`'`、`"`、`<`、`>`、`&`、`#`、`%`、`\`；
- 仍无法生成安全可读别名的，回退到方案 A 的 `/word/`；
- 链接仍用 `entry://<可读别名>`，`@@@LINK=<target>` 保持不变。

---

## 附：关键证据位置

| 内容 | 位置 |
|---|---|
| 别名键生成 | `_fixtools/mdxfix/converter.py:274` `link_alias_key()` |
| href 重写 | `_fixtools/mdxfix/converter.py:299` `rewrite_href()` |
| 别名记录补齐 | `_fixtools/mdxfix/converter.py:582` `add_link_aliases()` |
| ASCII 别名设计说明 | `_fixtools/docs/ARCHITECTURE.md` |
| EBWin4 链接重写 | `EBWin4.exe` `Form1.writeHtml` |
| EBWin4 链接点击处理 | `EBWin4.exe` `Form1.notify` |
| EBWin4 检索入口 | `EBWin4.exe` `Form1.DoSearch` |
| 修复后数据 | `_fixed_all/<词典名>/<词典名>.mdx` |
