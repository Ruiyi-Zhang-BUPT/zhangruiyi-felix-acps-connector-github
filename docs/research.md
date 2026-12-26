# Research — deerflow.github

## 问题

GitHub 仓库搜索与仓库 issue 列表的官方 REST 请求/响应形状、所需请求头与分页过滤语义是什么？原 DeerFlow GitHub 能力声明了什么？

## 一手来源

- GitHub 官方 REST 文档：Search repositories — https://docs.github.com/en/rest/search/search#search-repositories
- GitHub 官方 REST 文档：List repository issues — https://docs.github.com/en/rest/issues/issues#list-repository-issues
- GitHub 官方 REST 文档：API 版本与请求头 — https://docs.github.com/en/rest/about-the-rest-api/api-versions
- DeerFlow 能力目录（本工作区）：`deerflow-enterprise/source/deer-flow/backend/packages/harness/deerflow/capabilities/builtin.json` 中 `github` 条目（原目录插件声明，描述为“检索代码与仓库，跟进 Issue，协助审查 Pull Request”，无 in-tree tool schema）。

## 调研结论（固定在 0.1.0 的行为）

- 仓库搜索：`GET https://api.github.com/search/repositories?q=<query>&per_page=<n>`；响应 `total_count` 与 `items` 列表；`q` 上限 256 字符，`per_page` 上限 100（本项目上限 50）。
- 仓库 issue 列表：`GET https://api.github.com/repos/{owner}/{repo}/issues?state=<open|closed|all>&per_page=<n>`；响应是数组，且**包含 pull request**，需要用条目上的 `pull_request` 键区分并过滤。
- 推荐请求头：`Accept: application/vnd.github+json`、`X-GitHub-Api-Version: 2022-11-28`、`User-Agent`；带 token 时 `Authorization: Bearer <token>`。
- 原 DeerFlow `builtin.json` 只给出插件描述与配置（无 in-tree tool schema），因此能力字段由本项目按官方 API 定义并在 spec 固定。

## 方法说明

本仓库由独立 connector 项目承接 DeerFlow 原 `builtin.json` 的 `github` 能力（用户 R-05：每个 connector 新立项）。
API 事实取自 provider 官方文档与原 DeerFlow 参考实现（`deerflow-enterprise/source/deer-flow/backend/packages/harness/deerflow/capabilities/` 下的 `business.py` 与 `builtin.json`）；
测试全部离线（HTTP 类 connector 用本地 loopback fixture，database connector 用临时 SQLite 文件），不依赖真实凭据或外网。此文件只记录调研结论，不包含任何协议实现。
