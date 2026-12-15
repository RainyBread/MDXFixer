# 09 `rename` 重命名 `<旧词干>.css`，但不改写 MDX 正文中的 `<link href="<旧词干>.css">`

## 问题

`mdxfix/rename.py:158` 的 `plan_file_renames()` 会把 `<old_stem>.*`（MDX/MDD/CSS/PNG）
改名为 `<new_stem>.*`，但不会更新 MDX 正文内容。

对 `Korean.JKR` 执行 `mdfix.py rename` 后（输出在 `fixed/小学館 日韓辞典/`）：

- 文件已重命名：`Korean.JKR.mdx/.mdd/.css/.png` → `小学館 日韓辞典.mdx/.mdd/.css/.png`；
- 但 MDX 里 23,577 条正文仍包含：
  ```html
  <link rel="stylesheet" type="text/css" href="Korean.JKR.css">
  ```
- 目录里已不存在 `Korean.JKR.css`，因此对 `fixed/小学館 日韓辞典` 运行
  `audit --strict` 时 `res_miss=1`（原目录 `res_miss=0`）。

同类情况：`小学館 数え方の辞典/Kazoekata.mdx` 中全部 5107 条正文链接 `Kazoekata.css`；
`東京堂 表現類語辞典` 中链接 `表現類語辞典.css`（但该词典词干与 Title 相同，rename 不改
文件名，故不受影响）；`SKJ2` 的 MDX 没有 `<link>` 标签，样式依靠 `<stem>.css`，rename 后
`小学館 韓日辞典.css` 与 MDD 配对正常，不受此问题影响；`アルク` 链接的
`biaoxianwenxing.css` 不以词干命名，不随 rename 改名，也不受影响。

`rename` 工具的设计假设是 MONOKAKIDO 格式（正文 `<link>` 指向不会改名的 `style.css`，
`<stem>.css` 只是 EBWin4 的按词典 CSS 钩子）。EBWin4 本身有 `<词典名>.css` 钩子，重命名后
可能仍能加载 `小学館 日韓辞典.css`，但依赖正文 `<link>` 相对路径的阅读器
（GoldenDict / MDict 等）会找不到 `Korean.JKR.css` 而丢失样式。

## 影响词典

- `Korean.JKR`（已知问题要求重命名）已执行 rename，剩余 `<link>` 引用问题**暂时跳过**；
- 因此 `小学館 数え方の辞典` 未执行 rename（未改名以保持 `Kazoekata.css` 引用有效）；
- `東京堂 表現類語辞典`、`（アルク）…` 也保留原目录/文件名。

## 建议

1. `rename` 在重命名文件的同时，对 MDX 正文做精确替换：把
   `href="<old_stem>.css"`（以及 `<link ... href="<old_stem>.css">`）改写为
   `href="<new_stem>.css"`，或保留一份旧名 CSS 副本；
2. 对手写格式词典，仅在检测到正文引用会失效时提示用户选择是否同步改写；
3. 重命名完成后在报告中提示可能残留的旧文件名引用。
