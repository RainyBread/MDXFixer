# 02 缺少 `style.css` 时，输出 `<词典名>.css` 被覆盖为 0 字节

## 问题

`mdxfix/converter.py:638` 的 `build_css()` 只读取源目录的 `style.css`（以及 `css_extra`，
而 CLI `mdfix.py fix` 没有提供 `--css-extra` 选项，`css_extra` 为空）：

- 源目录没有 `style.css` 时只打印 `WARNING: style.css not found`，`self.css = ""`。
- `link_resources()`（`mdxfix/converter.py:711`）跳过复制 `style.css` 与 `<stem>.css`，
  然后把 `style.css` 和 `<stem>.css` 都写成空内容。

mdict3 的 5 本词典都**没有** `style.css`，样式都放在各自的 CSS 中：

| 词典 | 源目录 CSS | 与 MDX 词干关系 | `fix` 后结果 |
|---|---|---|---|
| `Korean.JKR` | `Korean.JKR.css` (7595 B) | 同名 | `Korean.JKR.css` 变为 0 B，并生成 0 B `style.css` |
| `SKJ2` | `SKJ2.css` (14329 B) | 同名 | `SKJ2.css` 变为 0 B，并生成 0 B `style.css` |
| `小学館 数え方の辞典` | `Kazoekata.css` (4961 B) | 同名 | `Kazoekata.css` 变为 0 B，并生成 0 B `style.css` |
| `東京堂 表現類語辞典` | `表現類語辞典.css` (2829 B) | 同名 | `表現類語辞典.css` 变为 0 B，并生成 0 B `style.css` |
| `（アルク）…` | `biaoxianwenxing.css` (7337 B)、`original css/biaoxianwenxing.css` | 不同名 | `biaoxianwenxing.css` 因文件名不同被复制保留，但生成的 `style.css` 与 `<stem>.css` 为 0 B；`original css/` 目录不复制 |

正文的 `<link rel="stylesheet" href="<stem>.css">`（如 `Kazoekata.css`、`Korean.JKR.css`）
在 `fix` 输出中会指向被清空的 0 字节文件，样式全部丢失。

## 复现

```bash
python mdfix.py fix --mode full --out <tmp> "E:/MyStorage/JapaneseDicts/mdict3/東京堂 表現類語辞典"
```

输出：

```text
WARNING: style.css not found
css 0 bytes
```

`<tmp>/東京堂 表現類語辞典_fixed/` 中 `style.css`、`表現類語辞典.css` 均为 0 字节。
其余 4 本同样复现（见本目录 `README.md` 的功能使用记录）。

## 建议

1. `build_css()` 在找不到 `style.css` 时，回退读取源目录已有的 `<stem>.css`（或扫描正文
   `<link href="*.css">` 引用的全部本地 CSS），不要直接把 `self.css` 置空。
2. `link_resources()` 应始终保留源目录原有 CSS 文件；只有在确实读到非空样式时才覆盖
   `<stem>.css`，并在写空时报警/中止。
3. 支持按词典格式自动把同名 `<stem>.css` 纳入 `css_extra`，或给 CLI 增加 `--css-extra`。
