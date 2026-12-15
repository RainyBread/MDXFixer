# 06 缺失的 MDD 资源只能检测，fixtool 无法补回（SKJ2）

## 问题

`SKJ2` 的 MDX 引用了 17 个 MDD 中不存在的资源（合计 6116 处引用），`audit --strict` 报告
`res_miss=17`：

| 资源路径 | 引用次数 |
|---|---:|
| `appendix\SKJ2-Hatsuon.html` | 1 |
| `appendix\SKJ2-Hensoku.html` | 5138 |
| `appendix\SKJ2-YougenKatsuyo.html` | 755 |
| `gaiji\62505.svg` | 1 |
| `gaiji\62509.svg` | 1 |
| `gaiji\62546.svg` | 2 |
| `gaiji\K-1127.png` | 2 |
| `gaiji\KR5448.svg` | 13 |
| `gaiji\KR6BD2.png` | 170 |
| `gaiji\KR821E.svg` | 1 |
| `gaiji\KR9055.svg` | 26 |
| `gaiji\U+E106.png` | 1 |
| `gaiji\U+E107.png` | 1 |
| `gaiji\h-1158.svg` | 1 |
| `gaiji\h-1159.png` | 1 |
| `gaiji\h-1160.png` | 1 |
| `gaiji\t-7295.svg` | 1 |

## MDD 现状

`SKJ2.mdd` 共 105,160 个条目：

- 6,167 个 `.aac` 音频：MDX 的 6,180 处 `sound://` 引用涉及的 6,167 个音频文件全部存在；
- 154 个 `.png`：正文引用的 png 全部存在；
- 98,839 个 `\NNNNNN.xml`（`\000001.xml` … `\098839.xml`）：内容是带
  `<html><head><link rel="stylesheet" href="SKJ2.css">...` 的完整文章 HTML，未被 MDX 引用；
- **没有** `appendix\`、`gaiji\` 目录下的条目。

## fixtool 的能力边界

- `audit` 能正确检测并列出缺失资源（`missing_resource_refs` / `missing_resource_samples`），
  这已用于本次检查。
- `fix` / `slim` / `noaudio` 只能复制/重打包已有 MDD 内容，不能生成缺失的附录页面或外字
  图片；工具也没有输出缺失清单 CSV 的命令。

## 影响词典

- `SKJ2`（重命名为 `fixed/小学館 韓日辞典/`）：17 类缺失资源无法补回，问题**暂时跳过**。
- 其余 4 本 `res_miss` 为 0（アルク的 38 见 04，为路径 scheme 导致的误报）。

## 建议

1. 需要从原始数据源（CASIO 原包或其他来源）补齐 `appendix\SKJ2-*.html` 与 `gaiji\*` 外字
   资源，再用工具重新打包 MDD；这超出 mdfix 当前功能。
2. 可在 `audit` 中增加 `--report-csv` 输出缺失资源清单及引用次数，便于人工补齐。
3. 可研究把 MDD 中 98,839 个未被引用的 `\NNNNNN.xml` 归类（例如作为冗余条目清理/瘦身），
   但当前 `slim` 只识别 `.js` 条目，不处理这类冗余资源。

## 重跑状态（mdfix 0.5.0，2026-12-15）

- `audit --report-csv` / `fix --report-csv` 已可用，清单已导出并保存在本目录：
  `mdict3_audit_report.csv`（17 行缺失资源）、`mdict3_fix_report.csv`（含 17 项缺失资源 +
  4 个真缺失 `entry://` 目标 `-ㄴ데다`/`-ㄴ데야`/`-ㄹ라도`/`-기로서야` 共 5 处引用被转为纯文本）。
- `SKJ2` 修复产物已重命名为 `fixed/小学館 韓日辞典/`，除 `res_miss=17` 外严格审计全部通过
  （`dup=0 alias_miss=0 href_miss=0 mdd_hdr=0`），EBWin4 可正常打开检索（含 `가경`、`ㄴ`）。
- 本项仍是唯一未完全解决的问题：缺失的 `appendix\SKJ2-*.html` 与 `gaiji\*` 需从原始数据源补齐。
