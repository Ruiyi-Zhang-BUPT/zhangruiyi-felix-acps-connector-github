# 01: 仓库搜索纵切：凭据 + REST 客户端 + search_repositories

**What to build:** 第一发 tracer bullet：manifest 声明 `deerflow.github.search_repositories`；带 token 与官方请求头调 `GET /search/repositories`，返回 total_count 与裁剪后的仓库摘要；缺 token 抛 `CAPABILITY_UNAVAILABLE`；manifest 可被共享 runtime 装载。

**Blocked by:** None (can start immediately)

**Status:** done

- [x] `load_manifests` 成功装载 manifest，`connector_id == deerflow.github`、`capability_count == 2`、`capabilities()` 与 manifest 一致。
- [x] GET `/search/repositories?q=...&per_page=...`，带 `Authorization: Bearer <token>`、`Accept`、`X-GitHub-Api-Version: 2022-11-28`、`User-Agent`。
- [x] 返回 `{"total_count": int, "repositories": [8 字段摘要...]}`；多余字段被丢弃；默认 limit 10。
- [x] `items` 非列表或 `total_count` 非整数（含 bool）抛 `ConnectorError`；缺 `GITHUB_TOKEN` 抛 `ConnectorUnavailableError`（`code=CAPABILITY_UNAVAILABLE`）。
- [x] 非法 query/limit/未知字段抛 `ConnectorInputError` 且无请求；fixture 测试离线通过。
