# 本次 MONOKAKIDO 109 本修复记录

- 日期：2026-12-13 ～ 2026-12-14
- 源目录：`E:\MyStorage\JapaneseDicts\moopoint_monokakido`
- 旧方案输出：`..\_fixed_all\<词典原名>\<词典原名>.mdx`（mk-link 别名方案）
- 新方案输出：`..\_fixed_all_word\<词典原名>\<词典原名>.mdx`（EBWin4 `/word/` 方案）
- 原词典未修改；MDD 使用硬链接复用。

## 首次修复（mk-link 方案）

| 项目 | 数值 |
|---|---:|
| 词典数 | 109 |
| 结构/资源校验通过 | 109 |
| EBWin4 EBLibCLR 打开 | 109 / 109 |
| 精确检索命中（自动/补测） | 107 / 109 |
| 源 MDX 总大小 | 3647.4 MB |
| 修复后 MDX 总大小 | 2882.2 MB |

剩余 2 本（`Oxford Learner's Thesaurus`、`研究社 露和辞典`）可以打开；其词条索引在原始
MDX 中同样无法被 EBLib 精确检索命中，属于原词典检索方式差异，不是修复造成的。

## `/word/` 链接方案试跑（2026-12-14）

按 `docs/MK_LINK_SCHEME.md` 方案 A 重新转换了全部 109 本：

- 转换日志：`_fixed_all_word\run.log`
- 严格校验：`_fixed_all_word\audit.log`
- 新旧名称对照：`_fixed_all_word\rename_map.csv`
- EBWin4 验证：`_fixed_all_word\eblib_verify.csv` / `eblib_verify.log`

结果：

| 项目 | 结果 |
|---|---:|
| 转换成功 | 109 / 109 |
| 严格校验通过 | 109 / 109 |
| `href="entry://mk-link-` 残留 | 0 |
| `/word/` 解码后找不到目标键 | 0 |
| 悬空内部链接 / 悬空别名 / 重复键 | 0 |
| 缺失 MDD 资源 | 0 |
| EBWin4 EBLibCLR 打开 | 109 / 109 |
| 自动精确检索命中 | 103 / 109 |

未命中的 6 本仍能正常打开，只是自动测试用的首个候选键没有命中；与旧方案相比，这是测试
键选择差异，不是 `/word/` 链接问题。`/word/` 目标键全部 ≤ 256 字符，因此没有回退别名。
EBWin4 点击后检索框/标题应显示目标词，而不是 `mk-link-<hash>`；最终 GUI 点击验收仍需用户
在 EBWin4 中确认。

## 相关文件

- `..\_fixed_all_word\rename_map.csv`：代码名/输出目录 → 词典原名
- `..\_fixed_all_word\audit.log`：109 本严格校验
- `..\_fixed_all_word\eblib_verify.csv`：EBWin4 打开/检索明细
- 旧方案记录仍在 `..\_fixed_all\README.md` / `VALIDATION.md`

## 复现流程

本次实际使用的是 `scripts/collection/` 下的项目脚本：

1. `batch_convert.py`：按 survey 批量转换（旧方案）；
2. `reaudit.py`：重新校验；
3. `rename_outputs.py`：按 MDX 头部 `Title` 重命名旧输出；
4. `rename_tree.py`：按 MDX 头部 `Title` 重命名新的 `_fixed` 输出树；
5. `tools/ebwin4/verify_eblib.py`：EBWin4 无窗口打开/检索；
6. `make_report.py` / `make_brief_cn.py`：生成 VALIDATION 与中文 README。

新项目建议直接用 `python mdfix.py`，不再依赖 `survey.csv` 和固定目录结构。其中
`python mdfix.py rename <目录>` 已将上述第 3、4 步的标题提取与重命名规则整合为可复用命令。
