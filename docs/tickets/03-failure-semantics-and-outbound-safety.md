# 03: 失败语义、重定向拒绝与错误脱敏

**What to build:** 让失败路径 fail-closed 且不泄漏 token：HTTP 403/500 与非法 JSON 是 `ConnectorError`；不跟随重定向；错误消息不含 token；非回环明文 http 被拒绝。

**Blocked by:** 01-repository-search-slice.md

**Status:** done

- [x] HTTP 403 与 302 抛 `ConnectorError`，消息包含状态码且不含 token；重定向时 fixture 只收到一次请求。
- [x] 非 JSON/非预期 JSON 类型抛 `ConnectorError`。
- [x] 非回环 `http://` GITHUB_API_URL 抛 `ConnectorUnavailableError`（不发请求）。
- [x] 对 `src/` 与 `acps-connector.json` 的协议关键词扫描无命中；全量测试在 3.12 本地通过。
