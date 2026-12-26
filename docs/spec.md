# Spec — deerflow.github (acps_connector_github)

> 来源：DeerFlow 原 `builtin.json` / 原 in-tree 业务能力语义，以及 `docs/research.md` 记录的一手来源。
> 发布方式：本地仓库（独立项目，`main` 分支），未 push；票据在 `docs/tickets/`。

## Problem Statement

DeerFlow 的 `github` 能力原为外置目录插件，只有描述（找代码、跟进 issue、审查 PR）与配置，没有 ACPs 原生能力、没有 in-tree tool schema，也不受共享 runtime 的 consent/audit/policy 治理。用户要求原目录插件能力全部 ACPs 原生重写、拆为独立 connector 项目（R-04/R-05），且不能以删除/停用代替。

## Solution

提供独立 repo `zhangruiyi-felix-acps-connector-github`：manifest 声明实际可用的只读能力 `deerflow.github.search_repositories` 与 `deerflow.github.list_issues`，用官方 GitHub REST（Bearer token）实现；凭据只从环境变量读取，缺凭据抛 `CAPABILITY_UNAVAILABLE`；共享 runtime 经 `ACPS_CONNECTOR_SPECS` 装载并治理。

## User Stories

1. 作为开发者，我想按关键词搜索 GitHub 仓库，以便找到相关项目。
2. 作为调用方，我想用 `limit` 控制搜索返回的仓库摘要条数（1–50，默认 10），以便控制返回量。
3. 作为调用方，我想在结果里看到 total_count 与精简后的仓库摘要，以便快速判断相关性。
4. 作为 issue 跟进者，我想列出指定仓库的 issue，以便分诊。
5. 作为 issue 跟进者，我想按 state（open/closed/all）过滤，并限制返回条数（1–100，默认 20）。
6. 作为 issue 跟进者，我想让 pull request 被自动排除，以便 issue 列表只包含 issue。
7. 作为调用方，我想让 issue 摘要不含 body，只保留编号/标题/状态/链接/作者/标签/时间/评论数，以便返回受控。
8. 作为调用方，我想在 query 为空或过长、owner/repo 含路径字符或为 `.`/`..`、state 非法、limit 越界时收到 `ConnectorInputError`，以便在请求前失败。
9. 作为 runtime 使用者，我想在未配置 `GITHUB_TOKEN` 时收到 `CAPABILITY_UNAVAILABLE`，以便不静默匿名调用。
10. 作为 runtime 使用者，我想在 GitHub 返回 403 等 HTTP 错误或无效 JSON/响应形状时得到 `ConnectorError`，以便记错误审计。
11. 作为安全审查者，我想让错误消息不含 token，且连接器不跟随重定向，以便凭据不泄漏、不被重放。
12. 作为 runtime 装载方，我想让 manifest 通过 `ACPS_CONNECTOR_SPECS` + `load_manifests` 校验，以便能力目录出现两个 `deerflow.github.*` 能力且 `origin` 为 `deerflow.github`。
13. 作为集成者，我想在仓库内看到红→绿测试证据与本地 fixture 测试，以便不依赖真实凭据也能复核请求形状。

## Implementation Decisions

- 两个能力 id 固定为 `deerflow.github.search_repositories` 与 `deerflow.github.list_issues`（connector_id = `deerflow.github`）；只读，不做写操作（不创建 issue、不评论、不合并 PR）。
- 凭据来自环境变量 `GITHUB_TOKEN`；`GITHUB_API_URL` 可选（默认官方），用于本地 fixture/受控代理。
- 实现只用 Python 标准库 `urllib`；入口为同进程 import 的 `CONNECTOR` 对象，不启动网络服务。
- 搜索：`q` + `per_page`；limit 1–50（默认 10）；query 1–256 字符；响应 `total_count` 必须是非 bool 整数且 `items` 是列表；摘要只含 8 个字段。
- issue 列表：路径用 `urllib.parse.quote` 编码 owner/repo；`state` 枚举 open/closed/all（默认 open）；limit 1–100（默认 20）；过滤 `pull_request` 条目；摘要只含 9 个字段（不含 body）。
- 固定请求头：Bearer token、`Accept: application/vnd.github+json`、`X-GitHub-Api-Version: 2022-11-28`、`User-Agent: zhangruiyi-felix-acps-connector-github/0.1.0`。
- 出站请求 20 秒超时、响应上限 2 MB、不跟随重定向；token 只在 header，不出现在 URL 与错误消息；只接受 https 的 API URL（回环测试可 http）。
- 错误分层：`ConnectorInputError`、`ConnectorError`、`ConnectorUnavailableError`（`code = CAPABILITY_UNAVAILABLE`，消息前缀）。
- limit 接受整数数字串（兼容 runtime 可能传入的字符串形式），其它类型与越界值拒绝。
- 声明：`search_repositories` purposes `[code.research, dependency.review]`、`public`、`allow_raw_sensitive=false`、30 天；`list_issues` purposes `[issue.triage, release.tracking]`、`internal`、`allow_raw_sensitive=false`、30 天。
- `capabilities()` 返回深拷贝；manifest 与模块内声明由测试断言一致。

## Testing Decisions

- 公共 seam：`CONNECTOR.capabilities()`、`CONNECTOR.invoke(capability_id, payload)`，以及 manifest + 共享 runtime `load_manifests`。只断言外部可观察行为：真实 HTTP 请求、返回结果、异常类型与消息。
- 本地 seam：`http.server` fixture 记录 GET 请求；解析路径/查询串并断言四个请求头；不 mock 内部函数。
- 覆盖：搜索请求形状与摘要裁剪、默认 limit、无效响应/非法输入；issue 列表过滤 PR、摘要裁剪、state/limit、owner/repo 守卫、无效响应；HTTP 403 与 token 不泄漏；重定向拒绝；缺 token / 非回环 http；`capabilities()` 防篡改；manifest↔`capabilities()` 一致；共享 loader 装载。
- 预期值来自官方文档与 fixtures（独立来源），不由被测代码计算。
- TDD 证据：`docs/evidence/red.txt`（实现前 `ModuleNotFoundError`）→ `docs/evidence/green.txt`（42 passed）。
- CI：GitHub Actions 在 Python 3.12 与 3.13 上运行测试；runtime 契约测试在未提供 `acps_refactored` 时 `importorskip`。

## Out of Scope

- 不创建/评论/关闭 issue，不创建 PR，不做代码扫描或仓库内容下载。
- 不实现其它 GitHub API（repos 详情、commits、actions、users 等）；`list_issues` 不做跨页遍历，只返回一页。
- 不实现 consent/audit/policy（由共享 runtime 负责），不自行返回 allow/deny。
- 不包含任何非 ACPs 的协议服务端、SDK 或端点。

## Further Notes

- 真实 GitHub token 未提供：本地 fixture 只验证请求形状，真实外部调用属 G4 未验证缺口。
- 原 builtin.json 的 GitHub 能力无 in-tree tool schema；本仓库的两个能力字段是依官方 REST 固定的一手定义，并在 spec 中声明。
