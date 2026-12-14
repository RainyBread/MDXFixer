# mdfix — MDX 词典修复工具

用于批量修复 MONOKAKIDO 导出的 MDX 词典在 EBWin4 中的常见问题：

- 查询后空白页：同一词条键下同时存在 JS 搜索占位和正文，先命中了占位记录；
- 内部跳转失效：`entry://` 链接包含日文/中文，或被百分号编码；
- 搜索占位词无法命中：`data-mk-search-query` / `data-mk-search-route` 记录依赖 JS；
- 样式/资源：`style.css`、`<词典名>.css`、`.mdd` 图片/音频/字体需要与 MDX 同目录配对。

工具只读取原词典，修复结果写入新目录，不修改源文件。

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
```

## 修复模式

| 模式 | 名称 | 处理内容 |
|---|---|---|
| `full` | 全面修复（推荐） | 去重/丢 JS 占位、内部链接改为 `/word/`、恢复占位词、清理脚本/工具栏、CSS/资源 |
| `index` | 修索引 | 去重/丢占位、内部链接改为 `/word/`、恢复占位词；保留原页面脚本与样式 |
| `blank` | 修空白 | 只去重并丢弃 JS 搜索占位，正文 HTML 原样保留 |
| `links` | 仅修内部链接 | 去重后把 `entry://` 跳转改为 EBWin4 可检索的 `/word/` 链接 |
| `css` | 仅修样式 | 去重后清理脚本、工具栏和 `shortcut.css` 引用 |
| `audit` | 仅校验 | 只检查，不写出 |

详细说明见 [docs/MODES.md](docs/MODES.md)。

### 输出目录

默认输出到被修复词典目录旁：

```text
...\词典目录\词典.mdx
        ↓
...\词典目录_fixed\词典.mdx
```

同一目录有多本 `.mdx` 时，输出目录会附加词干，例如 `...\词典目录_词干_fixed\`。使用 `--out` 时，每本词典输出到该根目录下的 `<词典目录名>_fixed\`。

已存在的输出目录默认跳过；加 `--overwrite` 覆盖。`--dry-run` 只打印计划。

## 校验

`fix` 默认在转换后运行结构校验 + MDD 资源引用检查，输出：

```text
records=... articles=... aliases=... dup=0 alias_miss=0 href_miss=0 nonascii=0 res_miss=0
```

`audit` 也可以单独校验原词典或修复后的词典：

```bat
python mdfix.py audit "D:\dicts\旺文社古語辞典\旺文社古語辞典.mdx"
```

## 仓库结构

```text
mdfix.py              CLI 启动器（python mdfix.py）
mdxfix/              核心包：converter / validator / audit / discovery / CLI
convert.py            兼容旧用法的薄壳
validate.py           兼容旧用法的薄壳
scripts/collection/   本次 109 本 MONOKAKIDO 词典的批量/后处理脚本
tools/analysis/       勘查与分析脚本
tools/ebwin4/         可选的 EBWin4/EBLibCLR 验证工具
docs/                 架构、模式、EBWin4 使用与本次修复记录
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

## EBWin4 使用

1. 关闭 EBWin4。
2. `ファイル(F)` → `辞書の追加`，选择修复后目录中的 `.mdx`。
3. 确保 `style.css`、`search-result-lists.css`、`<词典名>.css` 和所有 `.mdd` 与 `.mdx` 同目录。
4. 若列表里还有旧的代码名条目，删除后重新添加。

更多说明见 [docs/EBWIN4.md](docs/EBWIN4.md)。

## 已知限制

- 原 MONOKAKIDO 的动态全文/例句搜索没有完整移植；能静态恢复的已转为别名或结果页。
- 竖排 JS 被移除后，部分竖排词典可能显示为横排。
- 少量非 ASCII 锚点保持原样，个别可能定位不到。
- EBWin4 的 EBLibCLR 在某些图片/音频条目上调用 `GetText()` 会崩溃；验证脚本只做打开和精确检索，不读取正文。
- 内部链接使用 EBWin4 专用的 `/word/` 伪协议；GoldenDict/MDict 等其他阅读器不保证支持该跳转（正文和词条仍可读取）。
- 本工具面向 MONOKAKIDO 导出格式；其他 MDX 词典可尝试 `blank`/`css`，但内部链接规则可能需要调整。
