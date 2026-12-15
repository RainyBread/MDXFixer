# 08 `audit` 未解析别名链，把可解析的 140 条链式别名误报为 `alias_miss`

## 问题

`（アルク）どんなときどう使う日本語表現文型辞典［新装版］` 的 `audit --strict` 报告：

```text
records=2109 articles=1171 aliases=934 dup=6 alias_miss=140 ...
```

实际检查发现这 140 个 `alias_miss` **不是悬空别名**，而是别名指向另一个别名的链：

- 该词典共有 932 个别名键（938 条 `@@@LINK` 记录，含重复键冲突）；
- 792 个别名直接指向正文键（1 跳）；
- **140 个别名指向另一个别名键，再指向正文键（2 跳）**；
- 逐条跟踪结果：可解析 932 / 932，真正悬空 0、循环 0（如 `FreeMdict → freemdict`、
  `あいだ → 01_a`、`〜だけでなく → （ただ）〜だけでなく` 等）。

原因在 `mdxfix/validator.py:77`：

```python
missing_alias = sum(1 for t in aliases.values() if t not in articles)
```

只用 `aliases` 目标是否直接出现在 `articles` 集合判断，没有像
`converter.resolve_aliases()` 那样沿 `aliases` 链继续解析。

## 影响

- `audit` 对链式别名的词典产生假阳性计数（アルク `alias_miss=140`），影响对词典健康度的
  判断；但它不影响 `fixed/` 中的文件（该词典因 01–05 限制保持原样副本）。

## 建议

在 `validator.validate()` 中复用与 `converter.resolve_aliases()` 相同的逻辑：
对每个别名目标沿别名表最多追踪 N 跳，只有最终仍找不到正文或成环时才计入
`missing_alias_targets`，并可选输出 `alias_chains_resolved` 计数。
