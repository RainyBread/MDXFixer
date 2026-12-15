# 04 `file://images/...` 图片资源路径未被归一化或改写

## 问题

已知问题：“（アルク）…：图片加载效果差”。

- 该词典 MDX 正文有 38 种、共 51 处图片引用，全部写成：
  ```html
  <img alt="0001_img.ai" class="image" src="file://images/0001_img_opt.jpeg"/>
  ```
- 对应 MDD 的资源键是正确的 MDict 相对路径：
  ```text
  \images\0001_img_opt.jpeg
  ```
  38 个引用文件名在 MDD 中全部存在；MDD 共 56 个图片条目，其余 18 个（封面/页图等）
  未被该词典正文引用。
- 标准 MDict/EBWin4 正文引用 MDD 资源应使用相对路径 `images/xxxx.jpeg`（不带 `file://`）。
  `file://` 会被阅读器当作本地文件 URL 或无法映射到 MDD 资源键，导致图片显示异常。

## fixtool 当前行为

1. `audit` 的 `mdxfix/audit.py:48` `ref_paths()` 没有剥离 `file://` / `file:`：
   - `file://images/0001_img_opt.jpeg` 被转成 `file:\\images\0001_img_opt.jpeg`；
   - 与 MDD 键 `\images\...` 不匹配 → `audit --strict` 报告
     `missing_resource_refs=38`（示例：`file:\\images\0001_img_opt.jpeg`）。
2. `fix` 的 `transform_article()`（`mdxfix/converter.py:366`）只清理脚本/模板/工具栏并重写
   `entry://` 的 `href`，**不会改写任何 `src` 属性或 `file://` 路径**。
3. 对原词典运行 `fix --mode full` 后校验仍报 `res_miss=38`。
4. 该词典每个正文记录还包含 `<script type="text/javascript" src="kobo.js"></script>`
   （1170 条），`audit` 报告 `problems={'forbidden:<script': 1170}`；`full` 模式本应清理脚本，
   但因 01 号限制（正文未被识别）也未执行。

## 影响词典

- `（アルク）どんなときどう使う日本語表現文型辞典［新装版］`：图片问题**暂时跳过**，
  `fixed/` 中为原样副本。

## 建议

1. `ref_paths()` 对 `file://` / `file:` 前缀做归一化（去掉 scheme 和可选 host，转成相对路径），
   避免把实际存在的 MDD 资源误判为缺失。
2. `fix` 的 HTML 清理/改写阶段增加 `src="file://images/..."` → `src="images/..."`（或其他
   阅读器兼容的相对路径）的改写，并支持图片资源检查。
3. 修复 01 号正文识别问题后，`full` 模式应同时移除 `kobo.js` 的 `<script>` 引用。
