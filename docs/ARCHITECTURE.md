# 架构与修复原理

## 输入结构

一份 MONOKAKIDO 词典通常包含：

```text
词典目录/
  词典.mdx          正文、@@@LINK 别名、JS 搜索占位
  词典.mdd          主资源包（字体/图片/附录资源，原导出还混有搜索 JS）
  词典.1.mdd ...    分卷资源包（音频/图片/字体/PDF 或纯 JS 分卷）
  style.css         正文样式
  词典.css          EBWin4 词典个别 CSS 兜底
  *.css             附录、结果列表等共享样式
  settings.ini
  词典.png          图标
```

MDX 的 key 是查询索引。MONOKAKIDO 导出会把同一个搜索词写成“JS 占位记录”，
同时正文/别名也可能使用同一个 key；EBWin4 先命中占位记录，于是显示空白页。

## 处理流水线

`mdxfix/converter.py` 的 `Converter`：

1. `read()`：读取全部记录，按 key 分组；同时收集正文引用的本地 CSS。
2. `choose_records()`：每个 key 只保留一个记录，优先级
   `正文 > @@@LINK > 辅助记录`；所有非别名、非占位记录都按正文处理（不再依赖
   MONOKAKIDO 固定前缀）。同一 key 多条正文用 `<hr class="mdxfix-multi-article-sep"/>`
   拼接保留；纯 JS 占位 key 进入 `stub_keys` 待恢复。
3. `resolve_aliases()`：解析别名链，删除悬空/循环别名；正文为空但别名存在，或别名
   缺失比例异常高时报错中止，避免误删全部别名。
4. `resolve_multi_links()`：一个 key 有多个 `@@@LINK` 目标时，生成静态结果页。
5. `transform()`：按模式清理 HTML、重写 `entry://` 链接。
6. `recover_stubs()`：用正文 key 的表面形式、英文对译标签、拉丁词形变化恢复占位词；
   一个候选 → 别名，多个候选 → 静态结果页。
7. `resolve_leftover_hrefs()`：处理剩余链接；可恢复的转为标准 `entry://` 链接/结果页，
   无法恢复的转为普通 `<span>`，避免点击后出现空结果。
8. `add_multi_link_pages()` / `add_link_aliases()`：补齐结果页与特殊目标的 `@@@LINK` 别名。
9. `build_css()` / `write_mdx()` / `link_resources()`：写 MDX，复制/硬链接 MDD、CSS、图标；
   缺少 `style.css` 时回退读取 `<stem>.css`/正文引用的本地 CSS（不覆盖非空源 CSS）；
   发现非标准 MDD 头时自动重打包为 `Encrypted="No"`。

## 跨阅读器 `entry://` 链接

原文链接可能是：

```html
<a href="entry://absorbing%20%2852%29">...</a>
```

转换后：

```html
<a href="entry://absorbing (52)">...</a>
<a href="entry://A &amp; B">...</a>
<a href="entry://Adam’s apple">...</a>   <!-- 另有 @@@LINK=Adam's apple 别名记录 -->
```

规则见 `mdxfix/links.py`：

- **不再输出 `/word/`**（EBWin4 专用，GoldenDict/MDict 无法跳转）。
- EBWin4 的 `bword` 分支不做百分号解码，因此安全目标以原始 Unicode 写入 `entry://`；
  HTML 属性只用命名实体 `&amp; &quot; &lt; &gt;` 转义（不用 `&#...;`，因为 GoldenDict 的正则遇 `#` 截断）。
- 含 `'`、`#`、`?`、`%`、`\` 或控制字符的目标会破坏 EBWin4 正则 / JavaScript 字符串或
  GoldenDict URL/正则解析，因此生成近似全角字符的安全别名键（`'`→`’`、`#`→`＃`、
  `?`→`？`、`%`→`％`、`\`→`＼`；冲突加 `（2）` 后缀），并用 `@@@LINK=` 指向原正文。
  超过 256 字符的目标回退为 `mk-ref-<hash>` 别名。
- 别名键会避开所有原始 MDX key，确保不会覆盖真实词条。

## MDD 资源与安全清理

文章中的资源路径（如 `graphics/foo.svg`、`sound://audio/x.aac`、`fonts/system/x.otf`）会
按 MDD 内部路径（反斜杠、无前导斜杠）检查。`sound://` 是 MDict 的音频 scheme，EBWin4
原生支持；资源实际存放于 `.mdd` 分卷。

`mdxfix/mdd.py` 提供 MDD 发现、分类与重打包：

- MDD 编号约定：`<词典名>.mdd` 为主卷，`<词典名>.1.mdd`、`.2.mdd` … 为数字分卷，
  阅读器按顺序加载，因此删除分卷后必须连续重编号。
- `write_mdd()` / `repack_mdd()` 绕过 `mdict-utils` 写 MDD 时逐条读取整个 blob 的 O(n²) 问题，
  并在重打包后逐条回读比对 MD5，保证保留资源字节不变。

`mdxfix/slim.py`（**词典瘦身**）：

1. 删除所有条目均为 `.js` 的数字分卷；
2. 从主 `.mdd` 及其他混有 `.js` 的保留分卷剔除全部 `.js` 条目；
3. 剩余数字分卷连续重编号；
4. 默认输出 `<词典名>_slim`，`--in-place` 原地修改。

`mdxfix/noaudio.py`（**无音频版本**）：

1. 从 MDX 移除 `sound://` 音频 `<a>`、`audio-stop-button`、`audio-play-button` 和音频
   “unavailable”占位（保留普通不可用文本 span 及其他记录原样）；
2. 跳过纯音频 MDD 分卷，或从混有音频的保留分卷剔除音频条目，并重编号；
3. 其余文件硬链接/复制，并生成 `<输出目录名>.css` 兼容 EBWin4 目录名个别 CSS；
4. 默认输出 `<词典名>_无音频`。

## 词典重命名与配套文件

`mdxfix/rename.py` 沿用历史 `rename_tree.py` / `rename_outputs.py` 的提取规则：

- 只读取 MDX 头部（UTF-16LE 的 `Title` 属性），不加载正文；标题缺失时回退到旧 MDX 词干；
- 过滤非法 Windows 字符（换成全角近似字符）、控制字符，限制长度 120，避开 `CON` 等保留名；
- 目录改为词典名，并把 `<旧词干>.mdx`、`.mdd`、`.N.mdd`、`.css`、`.png` 等同词干文件同步改名（EBWin4 按词干配对 MDD 与个别 CSS）；
- 同批同名词典用旧目录名标签消歧为 `标题（标签）`；`_fixed` 后缀去掉，`_slim` / `_无音频` 变体后缀保留，同时重命名 `<目录名>.css` 镜像；
- 先规划全部改名并检查目标冲突，再用临时名分两阶段执行，失败时回滚；已是目标名的项跳过，因此可重复运行。

## 模块

| 文件 | 职责 |
|---|---|
| `mdxfix/converter.py` | 读取、去重、链接重写、占位恢复、写 MDX/MDD 配套 |
| `mdxfix/links.py` | 跨阅读器 `entry://` 转义规则、不安全字符判定、安全别名 |
| `mdxfix/validator.py` | 结构校验（重复 key、别名、href、残留标记） |
| `mdxfix/audit.py` | 在 validator 之上检查 MDD 资源引用与 MDD JS 条目 |
| `mdxfix/mdd.py` | MDD 分卷发现、JS/音频分类、重打包、写 MDD |
| `mdxfix/slim.py` | 词典瘦身（删除纯 JS 分卷、剔除 `.js`、重编号） |
| `mdxfix/noaudio.py` | 无音频版本生成 |
| `mdxfix/mddnorm.py` | 非标准 MDD 头（`Encrypted` 非 `No`/`0`）规范化重打包 |
| `mdxfix/rename.py` | 按 MDX 头部 `Title` 重命名词典目录与配套文件；同步改写 MDX 内 CSS `<link>` 引用 |
| `mdxfix/discovery.py` | 递归发现 `.mdx`、输出目录命名 |
| `mdxfix/modes.py` | 模式预设（阶段开关） |
| `mdxfix/cli.py` | 交互向导与 `fix` / `audit` / `slim` / `noaudio` / `mdd-normalize` / `rename` / `modes` 子命令 |
| `convert.py` / `validate.py` | 旧命令行兼容薄壳 |

## 输出约定

- 输出 MDX 文件名与输入相同，因此 MDD 分卷、`<词典名>.css`、图标仍按词干配对。
- `style.css` 与 `<词典名>.css` 始终写在输出目录（源目录没有任何 CSS 时除外）。
- MDD 优先硬链接（同卷），不能硬链接时复制；源文件不变（`slim --in-place` /
  `mdd-normalize --in-place` 除外）。
- 生成结果页时若源目录缺少 `search-result-lists.css`，写出最小兜底样式。

## 兼容性扩展

- **资源路径**：正文中的 `file://images/...` 改写为相对路径 `images/...`；`audit` 的
  `ref_paths()` 也剥离 `file:` scheme 后与 MDD 键比对。
- **链接恢复**：`rewrite_href()` 将 `entry://#fragment` 转为 `#fragment`；`recovery_candidates()`
  在精确/形态匹配失败后对查询做 `compact_key()` 紧凑匹配（去连字符/空格/中点等）。
  无法恢复的链接转为纯文本，目标写入 `Converter.neutralized_targets` 并通过
  `fix --report-csv` 输出。
- **审计**：`validator.validate()` 解析别名链（`alias_chains_resolved`）并区分
  `entry_fragment_hrefs`、记录缺失 entry 目标计数；`audit.py` 输出 MDD `Encrypted` 头信息
  与缺失资源计数。
- **报告 CSV**：`audit --report-csv` 与 `fix --report-csv` 输出列
  `mdx,kind,target,count`，`kind` 包括 `resource`、`entry_target`、
  `neutralized_entry_target`、`mdd_header`。
