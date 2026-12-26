"""ACPs-native connector: GitHub repository search and issue reading.

A native rewrite of DeerFlow's former ``github`` capability against the
official GitHub REST API, using only the Python standard library.  The module
exposes the ACPs connector object ``CONNECTOR`` with ``capabilities()`` and
``invoke(capability_id, payload)``.  It does not define a network service or
any protocol server; the shared runtime imports it in-process.

Configuration (read on every invoke, never accepted as payload fields):

* ``GITHUB_TOKEN`` - a token allowed to read the target repositories.  A token
  is always required, so an unconfigured connector fails closed instead of
  silently issuing anonymous calls.
* ``GITHUB_API_URL`` - optional, defaults to ``https://api.github.com``.

Official API: https://docs.github.com/en/rest
"""

from __future__ import annotations

import copy
import http.client
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

CONNECTOR_ID = "deerflow.github"
VERSION = "0.1.0"
USER_AGENT = "zhangruiyi-felix-acps-connector-github/0.1.0"

SEARCH_REPOSITORIES = "deerflow.github.search_repositories"
LIST_ISSUES = "deerflow.github.list_issues"
DEFAULT_API_URL = "https://api.github.com"
DEFAULT_API_VERSION = "2022-11-28"
MAX_RESPONSE_BYTES = 2_000_000
TIMEOUT_SECONDS = 20
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_NAME_RE = re.compile(r"[A-Za-z0-9_.-]{1,100}")

CAPABILITIES: list[dict[str, Any]] = [
    {
        "id": SEARCH_REPOSITORIES,
        "title": "GitHub 仓库搜索",
        "description": (
            "通过 GitHub REST 搜索仓库，返回 total_count 与仓库摘要"
            "（id/full_name/html_url/description/stargazers_count/language/archived/updated_at）。"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": 256,
                    "description": "GitHub 仓库搜索语法（q 参数）",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 50,
                    "default": 10,
                    "description": "最多返回的仓库摘要条数（1-50），默认 10",
                },
            },
            "required": ["query"],
            "additionalProperties": False,
        },
        "allowed_purposes": ["code.research", "dependency.review"],
        "max_data_class": "public",
        "allow_raw_sensitive": False,
        "retention_days": 30,
    },
    {
        "id": LIST_ISSUES,
        "title": "GitHub 仓库 Issue 列表",
        "description": (
            "列出指定 GitHub 仓库的 issue（不含 pull request），可按 state 过滤并限制条数，"
            "返回摘要字段。"
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "owner": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": 100,
                    "description": "仓库 owner（用户或组织）",
                },
                "repo": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": 100,
                    "description": "仓库名",
                },
                "state": {
                    "type": "string",
                    "enum": ["open", "closed", "all"],
                    "default": "open",
                    "description": "issue 状态过滤，默认 open",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 100,
                    "default": 20,
                    "description": "最多返回条数（1-100），默认 20",
                },
            },
            "required": ["owner", "repo"],
            "additionalProperties": False,
        },
        "allowed_purposes": ["issue.triage", "release.tracking"],
        "max_data_class": "internal",
        "allow_raw_sensitive": False,
        "retention_days": 30,
    },
]


class ConnectorError(RuntimeError):
    """A provider call failed; the runtime records it and fails closed."""


class ConnectorInputError(ConnectorError, ValueError):
    """The payload or capability id violates the declared contract."""


class ConnectorUnavailableError(ConnectorError):
    """Required configuration/credential is missing; no request was sent."""

    code = "CAPABILITY_UNAVAILABLE"

    def __init__(self, message: str) -> None:
        super().__init__(f"CAPABILITY_UNAVAILABLE: {message}")


def _require_object(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ConnectorInputError("payload must be a JSON object")
    return payload


def _reject_unknown(payload: dict[str, Any], allowed: set[str] | frozenset[str]) -> None:
    unknown = sorted(set(payload) - set(allowed))
    if unknown:
        raise ConnectorInputError(f"unknown field(s): {', '.join(unknown)}")


def _limit(
    payload: dict[str, Any], name: str, *, default: int, minimum: int, maximum: int
) -> int:
    raw = payload.get(name)
    if raw is None:
        return default
    if isinstance(raw, bool):
        value: Any = None
    elif isinstance(raw, int):
        value = raw
    elif isinstance(raw, str) and raw.isdigit() and len(raw) <= 6:
        value = int(raw)
    else:
        value = None
    if value is None or not minimum <= value <= maximum:
        raise ConnectorInputError(
            f"{name} must be an integer between {minimum} and {maximum}"
        )
    return value


def _base_url() -> str:
    raw = os.environ.get("GITHUB_API_URL", "").strip() or DEFAULT_API_URL
    parts = urllib.parse.urlsplit(raw)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise ConnectorUnavailableError("GITHUB_API_URL must be an http(s) URL")
    if parts.query or parts.fragment:
        raise ConnectorUnavailableError("GITHUB_API_URL must not contain a query or fragment")
    host = (parts.hostname or "").lower()
    if parts.scheme == "http" and host not in _LOOPBACK_HOSTS:
        raise ConnectorUnavailableError(
            "GITHUB_API_URL must use https unless it targets a loopback test server"
        )
    return raw.rstrip("/")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse redirects so the bearer token is never replayed elsewhere."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: D401
        return None


def _get_json(path: str, params: list[tuple[str, str]]) -> Any:
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if not token:
        raise ConnectorUnavailableError(
            "github connector is not configured: set GITHUB_TOKEN"
        )
    url = _base_url() + path
    if params:
        url = f"{url}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(
        url,
        method="GET",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": DEFAULT_API_VERSION,
            "User-Agent": USER_AGENT,
        },
    )
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
            status = response.status
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        raise ConnectorError(
            f"github HTTP {exc.code}; check token scopes, permissions and rate limits"
        ) from None
    except (urllib.error.URLError, OSError, ValueError, http.client.HTTPException):
        raise ConnectorError(
            "github network request failed; delivery may be unknown, check before retrying"
        ) from None
    if not 200 <= status < 300:
        raise ConnectorError(
            f"github HTTP {status}; check token scopes, permissions and rate limits"
        )
    if len(raw) > MAX_RESPONSE_BYTES:
        raise ConnectorError("github response exceeds the size limit")
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ConnectorError("github returned an invalid JSON response") from None


def _repository_summary(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": item.get("id"),
        "full_name": item.get("full_name"),
        "html_url": item.get("html_url"),
        "description": item.get("description"),
        "stargazers_count": item.get("stargazers_count"),
        "language": item.get("language"),
        "archived": bool(item.get("archived", False)),
        "updated_at": item.get("updated_at"),
    }


def _search_repositories(payload: Any) -> dict[str, Any]:
    body = _require_object(payload)
    _reject_unknown(body, {"query", "limit"})
    query = body.get("query")
    if not isinstance(query, str) or not query.strip():
        raise ConnectorInputError("query must be a non-empty string")
    if len(query) > 256:
        raise ConnectorInputError("query must be at most 256 characters")
    limit = _limit(body, "limit", default=10, minimum=1, maximum=50)
    data = _get_json(
        "/search/repositories", [("q", query), ("per_page", str(limit))]
    )
    if not isinstance(data, dict):
        raise ConnectorError("GitHub returned an invalid search response")
    total = data.get("total_count")
    items = data.get("items")
    if type(total) is not int or not isinstance(items, list):
        raise ConnectorError("GitHub returned an invalid search response")
    repositories = [
        _repository_summary(item) for item in items if isinstance(item, dict)
    ]
    return {"total_count": total, "repositories": repositories}


def _safe_name(value: Any, name: str) -> str:
    if (
        not isinstance(value, str)
        or value in (".", "..")
        or _NAME_RE.fullmatch(value) is None
    ):
        raise ConnectorInputError(
            f"{name} must be 1-100 characters of letters, digits, '_', '.', '-'"
        )
    return value


def _issue_summary(item: dict[str, Any]) -> dict[str, Any]:
    user = item.get("user")
    labels = item.get("labels")
    return {
        "number": item.get("number"),
        "title": item.get("title"),
        "state": item.get("state"),
        "html_url": item.get("html_url"),
        "user": user.get("login") if isinstance(user, dict) else None,
        "labels": [
            label.get("name") for label in labels if isinstance(label, dict)
        ]
        if isinstance(labels, list)
        else [],
        "created_at": item.get("created_at"),
        "updated_at": item.get("updated_at"),
        "comments": item.get("comments"),
    }


def _list_issues(payload: Any) -> dict[str, Any]:
    body = _require_object(payload)
    _reject_unknown(body, {"owner", "repo", "state", "limit"})
    owner = _safe_name(body.get("owner"), "owner")
    repo = _safe_name(body.get("repo"), "repo")
    state = body.get("state", "open")
    if state not in ("open", "closed", "all"):
        raise ConnectorInputError("state must be 'open', 'closed' or 'all'")
    limit = _limit(body, "limit", default=20, minimum=1, maximum=100)
    path = f"/repos/{urllib.parse.quote(owner, safe='')}/{urllib.parse.quote(repo, safe='')}/issues"
    data = _get_json(path, [("state", state), ("per_page", str(limit))])
    if not isinstance(data, list):
        raise ConnectorError("GitHub returned an invalid issue list")
    issues = [
        _issue_summary(item)
        for item in data
        if isinstance(item, dict) and "pull_request" not in item
    ]
    return {"issues": issues, "count": len(issues)}


class Connector:
    """The ACPs connector object referenced by the manifest entrypoint."""

    connector_id = CONNECTOR_ID
    version = VERSION

    def capabilities(self) -> list[dict[str, Any]]:
        """Return a defensive copy of the declared capabilities."""
        return copy.deepcopy(CAPABILITIES)

    def invoke(self, capability_id: str, payload: dict) -> dict[str, Any]:
        """Perform one GitHub REST read against the official API."""
        if capability_id == SEARCH_REPOSITORIES:
            return _search_repositories(payload)
        if capability_id == LIST_ISSUES:
            return _list_issues(payload)
        raise ConnectorInputError(f"unknown capability: {capability_id!r}")


CONNECTOR = Connector()
