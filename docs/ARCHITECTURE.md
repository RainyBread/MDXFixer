# 架构与修复原理

## 输入结构

一份 MONOKAKIDO 词典通常包含：

```text
词典目录/
  词典.mdx          正文、@@@LINK 别名、JS 搜索占位
  词典.mdd          主资源包
  词典.1.mdd ...    分卷资源包（图片/音频/字体/PDF）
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

1. `read()`：读取全部记录，按 key 分组。
2. `choose_records()`：每个 key 只保留一个记录，优先级
   `正文 > @@@LINK > 其他`；纯 JS 占位 key 进入 `stub_keys` 待恢复。
3. `resolve_aliases()`：解析别名链，删除悬空/循环别名。
4. `resolve_multi_links()`：一个 key 有多个 `@@@LINK` 目标时，生成静态结果页。
5. `transform()`：按模式清理 HTML、重写 `entry://` 链接。
6. `recover_stubs()`：用正文 key 的表面形式、英文对译标签、拉丁词形变化恢复占位词；
   一个候选 → 别名，多个候选 → 静态结果页。
7. `resolve_leftover_hrefs()`：处理剩余链接；可恢复的转 `/word/` 搜索链接/结果页，
   无法恢复的转为普通 `<span>`，避免点击后出现空结果。
8. `add_multi_link_pages()` / `add_link_aliases()`：补齐结果页；仅对超过 256 字符的
   目标保留 `@@@LINK` 回退别名。
9. `build_css()` / `write_mdx()` / `link_resources()`：写 MDX，复制/硬链接 MDD、CSS、图标。

## EBWin4 `/word/` 搜索链接

原文链接可能是：

```html
<a href="entry://absorbing%20%2852%29">...</a>
```

转换后：

```html
<a href="/word/%61%62%73%6F%72%62%69%6E%67%20%28%35%32%29">...</a>
```

`/word/` 是 EBWin4 的伪协议：点击后 EBWin4 对目标词执行检索，检索框/标题显示目标词
（如 `absorbing (52)`），而不是内部别名哈希。目标必须**逐字节**百分号编码（包括 ASCII
字母），因为 EBWin4 只在字符串以 `%` 开头时调用 `Uri.UnescapeDataString`。

超过 256 字符的目标会被 EBWin4 的 `DoSearch` 忽略，这种极少数情况回退为
`entry://mk-link-<hash>` + `@@@LINK`。当前 109 本词典的目标均在 256 字符以内。

## MDD 资源

文章中的资源路径（如 `graphics/foo.svg`、`sound://audio/x.aac`、`fonts/system/x.otf`）会
按 MDD 内部路径（反斜杠、无前导斜杠）检查。`sound://` 是 MDict 的音频 scheme，EBWin4
原生支持；资源实际存放于 `.mdd` 分卷。

## 模块

| 文件 | 职责 |
|---|---|
| `mdxfix/converter.py` | 读取、去重、链接重写、占位恢复、写 MDX/MDD 配套 |
| `mdxfix/validator.py` | 结构校验（重复 key、别名、href、残留标记） |
| `mdxfix/audit.py` | 在 validator 之上检查 MDD 资源引用 |
| `mdxfix/discovery.py` | 递归发现 `.mdx`、计算默认输出目录 |
| `mdxfix/modes.py` | 模式预设（阶段开关） |
| `mdxfix/cli.py` | 交互向导与 `fix` / `audit` / `modes` 子命令 |
| `convert.py` / `validate.py` | 旧命令行兼容薄壳 |

## 输出约定

- 输出 MDX 文件名与输入相同，因此 MDD 分卷、`<词典名>.css`、图标仍按词干配对。
- `style.css` 与 `<词典名>.css` 始终写在输出目录。
- MDD 优先硬链接（同卷），不能硬链接时复制；源文件不变。
