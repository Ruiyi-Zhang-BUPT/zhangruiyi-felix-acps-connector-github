# Changelog

## [0.1.0] - 2026-12-26

### Added

- Initial ACPs-native rewrite of DeerFlow's `github` capability as standalone connector `deerflow.github`.
- `acps-connector.json` manifest (schema `acps-r-connector/v0.2`) and `acps_connector_github:CONNECTOR` entrypoint with `capabilities()` / `invoke(capability_id, payload)`.
- Capabilities: `deerflow.github.search_repositories`, `deerflow.github.list_issues`.
- Stdlib-only implementation, fail-closed credential handling (`CAPABILITY_UNAVAILABLE`), local fixture tests, shared-runtime loader contract test, TDD red→green evidence, CI for Python 3.12/3.13.
