# zhangruiyi-felix-acps-connector-github

ACPs-native connector，重写 DeerFlow `builtin.json` 的 `github` 能力：搜索 GitHub 仓库并读取仓库 issue 列表（官方 REST）。
原 MCP-only 能力重写为 ACPs 原生 connector；本仓库不包含任何 MCP/A2A 协议实现、SDK 或端点。

- Connector id: `deerflow.github`
- Manifest: `acps-connector.json`（schema `acps-r-connector/v0.2`，api_version `acps-r-connector-api/v0.2`）
- Entrypoint: `acps_connector_github:CONNECTOR`
- Version: `0.1.0`
- Provider AIC: `1.2.156.3088.1.1.34C2.478BDF.3GF546.0JU4`（默认 AIC salt `0x1234` 下可校验）

## 用途

GitHub REST 只读能力：搜索仓库（`search_repositories`）与读取仓库 issue（`list_issues`，自动排除 pull request）。原 DeerFlow 只声明了 GitHub 插件的描述（找代码、跟进 issue、审查 PR）；本项目把最核心的只读检索语义固定为两个 ACPs 能力。

## 安装

要求 Python >= 3.12；运行时零第三方依赖（仅标准库）。

```bash
python -m pip install .          # 或 pip install -e .
```

安装后 entrypoint 模块 `acps_connector_github` 在 runtime 的 Python 环境中可 import；也可不安装，只要 `PYTHONPATH=<repo>/src`。

## 环境变量

凭据只在 connector 进程环境中读取，**不**作为 payload 字段、不写入结果或错误消息。

| 变量 | 必填 | 说明 |
|---|---|---|
| `GITHUB_TOKEN` | 是 | GitHub token（能读取目标仓库/issue）；公开搜索也要求 token，避免未配置时静默匿名调用 |
| `GITHUB_API_URL` | 否 | 默认 `https://api.github.com`；可指向本地测试 fixture；非回环地址必须 `https` |

缺必填变量时 `invoke` 抛 `ConnectorUnavailableError`：`code == "CAPABILITY_UNAVAILABLE"`，消息以 `CAPABILITY_UNAVAILABLE:` 开头；不发出任何请求，不假成功。

## Capabilities

| capability id | allowed_purposes | max_data_class | allow_raw_sensitive | retention_days |
|---|---|---|---|---|
| `deerflow.github.search_repositories` | code.research, dependency.review | public | false | 30 |
| `deerflow.github.list_issues` | issue.triage, release.tracking | internal | false | 30 |

- `capabilities()` 返回与 manifest `capabilities` 完全一致的 list（runtime loader 逐字段对比）。
- 声明的 purpose 用于 runtime 的 purpose 匹配；capability 自身不返回 allow/deny，也不读写 consent/audit store。
- invoke 只接受声明的字段；未知 capability、未知字段、错误类型、越界值抛 `ConnectorInputError`（`ConnectorError` 且是 `ValueError`）。
- 错误类型：`ConnectorError(RuntimeError)` 为基类；`ConnectorInputError(ConnectorError, ValueError)` 为输入/契约错误；`ConnectorUnavailableError(ConnectorError)` 表示凭据/配置缺失。

## 行为

- `deerflow.github.search_repositories(query, limit=10)` → `GET /search/repositories?q=<query>&per_page=<1-50>`；返回 `{"total_count": <int>, "repositories": [摘要...]}`。
- 仓库摘要只保留 `id`、`full_name`、`html_url`、`description`、`stargazers_count`、`language`、`archived`、`updated_at`；其余字段丢弃。
- `deerflow.github.list_issues(owner, repo, state='open', limit=20)` → `GET /repos/{owner}/{repo}/issues?state=<open|closed|all>&per_page=<1-100>`；过滤掉带 `pull_request` 的条目；返回 `{"issues": [...], "count": <n>}`。
- issue 摘要只保留 `number`、`title`、`state`、`html_url`、`user`（login）、`labels`（name 列表）、`created_at`、`updated_at`、`comments`；不返回 `body`。
- `list_issues` 只取一页（`per_page=limit`），过滤 pull request 后条数可能少于 `limit`；不自动翻页补足。
- 所有请求带 `Authorization: Bearer <token>`、`Accept: application/vnd.github+json`、`X-GitHub-Api-Version: 2022-11-28`、`User-Agent: zhangruiyi-felix-acps-connector-github/0.1.0`。
- `owner`/`repo` 只允许 `[A-Za-z0-9_.-]{1,100}` 且拒绝 `.`/`..`；`query` 1–256 字符；limit 越界或多余字段抛 `ConnectorInputError`。
- `total_count` 必须是非 bool 整数且 `items` 为列表；`list_issues` 响应必须是列表，否则抛 `ConnectorError`。

## 保证边界

- 只实现上表能力，不扩展到 provider 的其它 API。
- 不读写 runtime 的 consent/audit store；`invoke` 抛错由 runtime fail-closed 记 `CAPABILITY_UNAVAILABLE`/错误审计，不产生 allow。
- 凭据只从环境变量读取；错误消息不包含 webhook URL、token 或 secret。
- 本地 `http.server` fixture 验证请求形状、认证/签名（如适用）、结果与错误语义，**不等于**真实外部调用成功；真实外部调用验证状态见 `docs/acceptance/README.md`。
- `provider_aic` 使用默认 salt `0x1234` 可校验的示例 AIC；若部署的 runtime 使用不同 `ACPS_AIC_SALT`，需按该 salt 重新签发并更新 manifest（由部署方处理，本仓库不修改 runtime）。
- 版本 `0.1.0` 为初始实现；升级 manifest 属于新 commit，runtime 不热加载。

## 测试

```bash
python -m pytest -o addopts= -q
```

共享 runtime loader 契约测试（`tests/test_runtime_contract.py`）在 `acps_refactored` 可 import 时运行，否则 `importorskip`：

```bash
PYTHONPATH=src:<path-to-acps-refactored>/src python -m pytest -o addopts= -q tests/test_runtime_contract.py
```

TDD 红→绿记录在 `docs/evidence/red.txt` 与 `docs/evidence/green.txt`（测试先写、实现后写；红跑为 `ModuleNotFoundError`，绿跑为本仓库全部测试通过）。

## 与共享 runtime 的注册

```bash
export ACPS_CONNECTOR_SPECS="$(pwd)/acps-connector.json"      # 冒号分隔的绝对路径
export PYTHONPATH="$(pwd)/src:<path-to-acps-refactored>/src"
python -m acps_refactored.native_runtime
```

runtime 启动时经 `acps_refactored.native_runtime.connector_contract.load_manifests` 校验 schema/api_version/字段/`connector_id` 前缀/`provider_aic`/entrypoint import，并对比 `capabilities()` 与 manifest；任何不一致 exit 2（fail-closed）。本仓库不修改 runtime 源码，不自行启动网络服务。

## 文档

- [`docs/research.md`](docs/research.md) — 一手来源调研与固定下来的 API 事实
- [`docs/spec.md`](docs/spec.md) — to-spec 规格（Problem/Solution/User Stories/Decisions/Testing/Out of Scope）
- [`docs/tickets/`](docs/tickets/) — 纵切票据（What to build / Blocked by / AC）
- [`docs/evidence/red.txt`](docs/evidence/red.txt)、[`docs/evidence/green.txt`](docs/evidence/green.txt) — TDD 证据
- [`docs/acceptance/README.md`](docs/acceptance/README.md) — 本地验收与真实外部调用缺口
- [`CHANGELOG.md`](CHANGELOG.md)

## License

Apache-2.0，见 [`LICENSE`](LICENSE)。
