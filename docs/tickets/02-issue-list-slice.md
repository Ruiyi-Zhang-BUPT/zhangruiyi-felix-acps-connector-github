# 02: 仓库 issue 列表纵切

**What to build:** 在同一 REST 客户端上增加 `deerflow.github.list_issues`：按 owner/repo 读取 issue 一页，按 state 过滤并限制条数，自动排除 pull request，返回裁剪后的 issue 摘要。

**Blocked by:** 01-repository-search-slice.md

**Status:** done

- [x] GET `/repos/{owner}/{repo}/issues?state=...&per_page=...`；默认 state=open、limit=20（1–100）。
- [x] 响应数组里带 `pull_request` 的条目被过滤；`count` 只统计返回的 issue。
- [x] issue 摘要只含 number/title/state/html_url/user(login)/labels(name)/created_at/updated_at/comments，不含 body。
- [x] 响应不是列表抛 `ConnectorError`；owner/repo 只允许 `[A-Za-z0-9_.-]{1,100}` 且拒绝 `.`/`..`，非法 state/limit 抛 `ConnectorInputError`。
