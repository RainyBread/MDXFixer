# EBWin4 使用与验证

## 导入词典

1. 关闭 EBWin4。
2. 打开 `ファイル(F)` → `辞書の追加`。
3. 选择修复目录中的 `<词典名>.mdx`。
4. 确认词典列表显示的是文件名（EBWin4 用文件名词干作为词典显示名）。若目录/文件仍是代码名，先运行 `python mdfix.py rename <目录>`，它会把目录与 `.mdx`/`.mdd`/`.css`/图标一起改为 MDX 头部的 `Title`。

如果之前添加过代码名（如 `OKG11.J`）的旧条目，删除后重新添加新目录，避免重复。

## 目录内必须保留的文件

与 `.mdx` 同目录：

- `<词典名>.mdd`、`<词典名>.1.mdd`、`<词典名>.2.mdd` ……
- `style.css`
- `<词典名>.css`
- `search-result-lists.css`、`search-tabs.css`（如有结果页/附录）
- `settings.ini`（如有）
- `<词典名>.png`（图标，可选）

EBWin4 会把外部 CSS 复制到其资源缓存后应用；MDD 分卷按词干自动识别。因此 **不要单独移动
`.mdx`**，也不要在重命名时只改 `.mdx` 而漏掉 `.mdd`/`.css`。

## 无窗口验证（可选）

`tools/ebwin4/eblib_query.ps1` 通过 EBLibCLR 加载词典，不创建窗口。先设置：

```bat
set EBWIN4_HOME=D:\MySoftware\EBWin4
```

然后：

```bat
powershell -NoProfile -ExecutionPolicy Bypass -File tools\ebwin4\eblib_query.ps1 ^
  -Mdx "D:\fixed\旺文社古語辞典\旺文社古語辞典.mdx" -Word "こころ" -TitlesOnly
```

批量验证脚本 `tools/ebwin4/verify_eblib.py` 默认读取本次项目的 `_fixed_all`，其他目录用
`--root` 指定：

```bat
python tools\ebwin4\verify_eblib.py --root "D:\fixed"
```

它只执行加载 + 精确检索，不调用 `GetText()`；后者在部分图片/音频条目上会让 EBLibCLR
原生崩溃。

说明：词典显示名来自文件名词干，而不是 MDX 头部的 `Title`，所以按词典原名重命名文件是
有实际意义的。

## 常见问题

**查询仍然空白**
- 确认添加的是修复后的 `.mdx`，不是原文件；
- 用 `mdfix.py audit` 检查 `dup`/`alias_miss`；
- 尝试 `--mode full` 重新修复。

**样式不生效**
- 确认 `style.css` 和 `<词典名>.css` 与 `.mdx` 同目录；
- EBWin4 可能缓存旧 CSS，删除 `%APPDATA%\EBWin4\files\` 下对应缓存或重新添加词典。

**图片/音频不显示**
- 确认 `.mdd` 分卷齐全且与 `.mdx` 同词干；
- `sound://audio/...` 是 EBWin4 支持的音频 scheme；
- 用 `mdfix.py audit` 查看 `res_miss`。

**点击链接没有反应**
- `full`/`links` 模式会把可恢复的链接转成跨阅读器兼容的标准 `entry://` 链接（EBWin4、GoldenDict、MDict 均可跳转）；
- 含 `' # ? % \` 的极少数目标通过近似全角别名 + `@@@LINK=` 指向正文；
- 无法恢复的链接会被转为普通文本，避免出现空查询页。

**EBWin4 无法打开词典 / MDD 头 `Encrypted="2"`**
- 用 `python mdfix.py audit --strict <词典>` 查看 `mdd_hdr` 计数；非标准头 MDD 会被列在
  `mdd_nonstandard_headers` / `--report-csv` 中；
- `python mdfix.py mdd-normalize <词典>` 可单独把 MDD 重打包为 `Encrypted="No"`（默认输出
  `<词典名>_mdd`，可加 `--in-place` 或 `--out`）；
- `python mdfix.py fix` 现在也会在复制 MDD 时自动规范化非标准头。

**词典瘦身 / 无音频版本**
- `python mdfix.py slim <词典>`：删除纯 JS 分卷、剔除主 `.mdd` 中的 `.js` 条目并重编号；
  同时规范化非标准 MDD 头；
- `python mdfix.py noaudio <词典>`：生成 `<词典名>_无音频`（移除音频分卷与音频控件，其余内容不变）；
- `python mdfix.py rename <词典或目录>`：按 MDX `Title` 重命名词典目录和配套文件，并同步改写
  MDX 正文里的 `<link href="<旧词干>.css">`；`--dry-run` 先查看计划。

**非 MONOKAKIDO 词典 / 重复键 / 缺失链接**
- 正文不再依赖 MONOKAKIDO 固定前缀；同一 key 的多条正文用分隔符合并保留；
- 缺少 `style.css` 时保留源 `<stem>.css`/正文引用的 CSS；`file://images/...` 自动转为相对路径；
- `entry://육십-갑자` 这类连字符差异会尝试紧凑匹配到 `육십갑자`；`entry://#index` 转为 `#index`；
- 确实不存在的链接目标转为纯文本并出现在 `fix --report-csv` 的
  `neutralized_entry_target` 行；缺失资源用 `audit --report-csv` 导出清单。
