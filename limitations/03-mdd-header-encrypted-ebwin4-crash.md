# 03 アルク MDD 头部 `Encrypted="2"` 导致 EBWin4 读取失败，CLI 无重建 MDD 头功能

## 问题

已知问题：“（アルク）どんなときどう使う日本語表現文型辞典［新装版］：在 EBWin4 上读取失败”。

实际根因是 **MDD 文件头部不兼容**，不是 MDX 结构：

- `（アルク）…［新装版］.mdd` 头部（516 字节 UTF-16LE）：
  ```xml
  <Library_Data GeneratedByEngineVersion="2.0" RequiredEngineVersion="2.0"
    Format="" KeyCaseSensitive="No" StripKey="No" Encrypted="2" RegisterBy="EMail"
    Description="FreeMdict.com 转制 转载注明出处，感谢数据提供者！"
    Title="日本語表現文型辞典" Encoding="" CreationDate="2019-7-29"/>
  ```
- 其余两本 MDD（`Korean.JKR.mdd`、`SKJ2.mdd`）的头部均为 `Encrypted="No"`。
- 该 MDD 有 56 个条目，全部为图片（`\images\...`），0 个 `.js`、0 个音频条目。

## 验证（EBWin4 EBLibCLR，`tools/ebwin4/eblib_query.ps1`）

| 场景 | 结果 |
|---|---|
| 原词典目录（MDX + 原 MDD），查询 `index` | PowerShell 进程退出码 **127**，无 JSON 输出（EBWin4 打开崩溃） |
| 仅把原 MDX 复制到临时目录（无 MDD），查询 `index` | 正常返回 `count=1`，`title="index"` |
| 用 `mdxfix.mdd.write_mdd` 把原 MDD 的 56 个图片条目原样重打包为 `Encrypted="No"` 的 MDD，与原 MDX 放一起查询 `index` | 正常返回 `count=1`，可打开 |
| 对原词典运行 `mdfix.py fix --mode full` 的输出（MDD 被硬链接原样保留） | 仍然退出码 **127** |

即：EBWin4 无法加载 `Encrypted="2"`（key info block 加密标志）的 MDD；重建为标准
`Encrypted="No"` 头后即可正常打开。重打包只改变头部与容器结构，56 个图片内容不变。

## 为什么 fixtool CLI 无法修复

- `mdxfix/mdd.py` 已有 `write_mdd()` / `repack_mdd()`，但 `repack_mdd()` 在
  `drop == 0` 时不写出文件；`slim.py:53` 只在存在 `.js` 条目时 `action="repack"`；
  `noaudio.py:146` 只在存在音频条目时 `action="repack"`。
- アルク MDD 既无 `.js` 也无音频，因此 `slim` 与 `noaudio` 都只是硬链接原 MDD，
  `fix` 的 `link_resources()` 也是硬链接原 MDD；没有任何 CLI 子命令会重建该 MDD 头，
  `audit` 也不会报告 MDD 的 `Encrypted` 头异常。
- 本次仅用 `mdxfix.mdd.write_mdd` 做了根因诊断验证，按“严格按照工具功能、功能有限则写文档
  并跳过”的要求，未把自定义重建 MDD 的输出放入 `fixed/`。

## 影响词典

- `（アルク）どんなときどう使う日本語表現文型辞典［新装版］`：`fixed/` 中为原样副本，
  EBWin4 读取失败问题**暂时跳过**。

## 建议

1. 在 `slim` / `noaudio` / `fix` 之外增加 `mdfix.py mdd-normalize`（或 `mdd-repack`）命令，
   对所有 MDD（或 `Encrypted` 不是 `No`/`0` 的 MDD）重打包为 `Encrypted="No"` 标准头并
   逐条 MD5 校验。
2. 或扩展 `fix`：发现 MDD 头部 `Encrypted` 值非标准时自动用 `repack_mdd`（drop_fn 恒 False
   也允许写出）重写 MDD。
3. `audit` 输出中增加 MDD 头部 `Encrypted` / 兼容性提示。

## 复核补充（2026-12-15，mdfix 0.5.0 重跑）

重新做隔离测试发现：EBWin4 EBLibCLR 崩溃还有**文件名词干长度**因素——
原词干 `（アルク）どんなときどう使う日本語表現文型辞典［新装版］`（28 字符）在
`AddDictionary` 时即崩溃（短名或 Title 词干 `どんなときどう使う日本語表現文型辞典［新装版］`
（23 字符）均可打开，即使配原 `Encrypted="2"` MDD 也能打开）。因此原“读取失败”是
长词干文件名（可能叠加旧环境因素）导致的，`rename` 按 Title 重命名后该问题消除；
`fix` 同时把 MDD 头规范化为 `Encrypted="No"`（56 个图片条目 MD5 校验一致）。
最终 `fixed/どんなときどう使う日本語表現文型辞典［新装版］/` 已通过 EBWin4 打开与检索验证
（`index`、`01_a` 均 `count=1`），严格审计全部通过（`mdd_hdr=0 res_miss=0`）。
