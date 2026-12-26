"""Behavior tests for the ACPs-native GitHub REST connector."""

from __future__ import annotations

import json
import urllib.parse
from pathlib import Path

import pytest

from acps_connector_github import (
    CAPABILITIES,
    CONNECTOR,
    ConnectorError,
    ConnectorInputError,
    ConnectorUnavailableError,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
SEARCH = "deerflow.github.search_repositories"
LIST_ISSUES = "deerflow.github.list_issues"
TOKEN = "gh-test-token"

SEARCH_ITEM = {
    "id": 1,
    "full_name": "octo-org/acps-demo",
    "html_url": "https://github.com/octo-org/acps-demo",
    "description": "ACPs demo",
    "stargazers_count": 7,
    "language": "Python",
    "archived": False,
    "updated_at": "2026-01-01T00:00:00Z",
    "owner": {"login": "octo-org"},
    "private": False,
    "extra": "not exposed",
}
SEARCH_SUMMARY = {
    key: SEARCH_ITEM[key]
    for key in (
        "id",
        "full_name",
        "html_url",
        "description",
        "stargazers_count",
        "language",
        "archived",
        "updated_at",
    )
}

ISSUES = [
    {
        "number": 12,
        "title": "Fix signing",
        "state": "open",
        "html_url": "https://github.com/octo-org/acps-demo/issues/12",
        "user": {"login": "octocat"},
        "labels": [{"name": "bug"}, {"name": "p1"}],
        "created_at": "2026-01-01T00:00:00Z",
        "updated_at": "2026-01-02T00:00:00Z",
        "comments": 3,
        "body": "raw issue body is not exposed",
    },
    {
        "number": 13,
        "title": "A pull request",
        "state": "open",
        "html_url": "https://github.com/octo-org/acps-demo/pull/13",
        "user": {"login": "octocat"},
        "labels": [],
        "pull_request": {"url": "https://api.github.com/repos/octo-org/acps-demo/pulls/13"},
    },
    {
        "number": 14,
        "title": "Document setup",
        "state": "open",
        "html_url": "https://github.com/octo-org/acps-demo/issues/14",
        "user": {"login": "hubot"},
        "labels": [{"name": "docs"}],
        "created_at": "2026-01-03T00:00:00Z",
        "updated_at": "2026-01-04T00:00:00Z",
        "comments": 0,
    },
]


def _configure(monkeypatch, server, *, token: str = TOKEN) -> None:
    monkeypatch.setenv("GITHUB_TOKEN", token)
    monkeypatch.setenv("GITHUB_API_URL", f"http://127.0.0.1:{server.server_port}")


def _query(request: dict) -> dict[str, str]:
    return dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(request["path"]).query))


def test_capabilities_match_the_manifest_contract():
    manifest = json.loads((REPO_ROOT / "acps-connector.json").read_text(encoding="utf-8"))
    assert manifest["connector_id"] == "deerflow.github"
    assert manifest["entrypoint"] == "acps_connector_github:CONNECTOR"
    assert manifest["capabilities"] == CAPABILITIES == CONNECTOR.capabilities()
    assert sorted(capability["id"] for capability in manifest["capabilities"]) == [
        LIST_ISSUES,
        SEARCH,
    ]
    for capability in manifest["capabilities"]:
        assert capability["id"].startswith("deerflow.github.")
        assert capability["input_schema"]["type"] == "object"
        assert len(capability["allowed_purposes"]) >= 2


def test_capabilities_returns_a_defensive_copy():
    first = CONNECTOR.capabilities()
    first[0]["allowed_purposes"].append("tampered")
    first[0]["input_schema"]["properties"].clear()
    assert CONNECTOR.capabilities() == CAPABILITIES


def test_search_repositories_returns_trimmed_results(monkeypatch, http_server):
    payload = {"total_count": 2, "incomplete_results": False, "items": [SEARCH_ITEM]}
    server = http_server(lambda n, r: (200, payload))
    _configure(monkeypatch, server)

    result = CONNECTOR.invoke(SEARCH, {"query": "acps connector", "limit": 2})

    assert result == {"total_count": 2, "repositories": [SEARCH_SUMMARY]}
    assert len(server.requests) == 1
    request = server.requests[0]
    assert request["method"] == "GET"
    parts = urllib.parse.urlsplit(request["path"])
    assert parts.path == "/search/repositories"
    assert _query(request) == {"q": "acps connector", "per_page": "2"}
    assert request["headers"]["authorization"] == f"Bearer {TOKEN}"
    assert request["headers"]["accept"] == "application/vnd.github+json"
    assert request["headers"]["x-github-api-version"] == "2022-11-28"
    assert request["headers"]["user-agent"] == "zhangruiyi-felix-acps-connector-github/0.1.0"


def test_search_repositories_defaults_to_ten(monkeypatch, http_server):
    server = http_server(lambda n, r: (200, {"total_count": 0, "items": []}))
    _configure(monkeypatch, server)

    result = CONNECTOR.invoke(SEARCH, {"query": "sqlite"})

    assert result == {"total_count": 0, "repositories": []}
    assert _query(server.requests[0]) == {"q": "sqlite", "per_page": "10"}


@pytest.mark.parametrize(
    "response",
    [
        {"items": "not-a-list", "total_count": 0},
        {"items": []},
        {"items": [], "total_count": True},
        ["not", "an", "object"],
    ],
)
def test_search_repositories_rejects_invalid_responses(monkeypatch, http_server, response):
    server = http_server(lambda n, r: (200, response))
    _configure(monkeypatch, server)

    with pytest.raises(ConnectorError):
        CONNECTOR.invoke(SEARCH, {"query": "sqlite"})


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"query": ""},
        {"query": "   "},
        {"query": 5},
        {"query": "x" * 257},
        {"query": "sqlite", "limit": 0},
        {"query": "sqlite", "limit": 51},
        {"query": "sqlite", "limit": True},
        {"query": "sqlite", "limit": "9" * 5000},
        {"query": "sqlite", "extra": 1},
        "not a dict",
        None,
    ],
)
def test_search_repositories_invalid_payloads_are_rejected(monkeypatch, http_server, payload):
    server = http_server(lambda n, r: (200, {"total_count": 0, "items": []}))
    _configure(monkeypatch, server)

    with pytest.raises(ConnectorInputError):
        CONNECTOR.invoke(SEARCH, payload)

    assert server.requests == []


def test_list_issues_excludes_pull_requests_and_trims_fields(monkeypatch, http_server):
    server = http_server(lambda n, r: (200, ISSUES))
    _configure(monkeypatch, server)

    result = CONNECTOR.invoke(LIST_ISSUES, {"owner": "octo-org", "repo": "acps-demo"})

    assert result == {
        "issues": [
            {
                "number": 12,
                "title": "Fix signing",
                "state": "open",
                "html_url": "https://github.com/octo-org/acps-demo/issues/12",
                "user": "octocat",
                "labels": ["bug", "p1"],
                "created_at": "2026-01-01T00:00:00Z",
                "updated_at": "2026-01-02T00:00:00Z",
                "comments": 3,
            },
            {
                "number": 14,
                "title": "Document setup",
                "state": "open",
                "html_url": "https://github.com/octo-org/acps-demo/issues/14",
                "user": "hubot",
                "labels": ["docs"],
                "created_at": "2026-01-03T00:00:00Z",
                "updated_at": "2026-01-04T00:00:00Z",
                "comments": 0,
            },
        ],
        "count": 2,
    }
    request = server.requests[0]
    assert request["method"] == "GET"
    parts = urllib.parse.urlsplit(request["path"])
    assert parts.path == "/repos/octo-org/acps-demo/issues"
    assert _query(request) == {"state": "open", "per_page": "20"}
    assert request["headers"]["authorization"] == f"Bearer {TOKEN}"


def test_list_issues_honours_state_and_limit(monkeypatch, http_server):
    server = http_server(lambda n, r: (200, []))
    _configure(monkeypatch, server)

    assert CONNECTOR.invoke(
        LIST_ISSUES, {"owner": "octo-org", "repo": "acps-demo", "state": "closed", "limit": 5}
    ) == {"issues": [], "count": 0}

    assert _query(server.requests[0]) == {"state": "closed", "per_page": "5"}


def test_list_issues_rejects_an_invalid_response(monkeypatch, http_server):
    server = http_server(lambda n, r: (200, {"message": "not a list"}))
    _configure(monkeypatch, server)

    with pytest.raises(ConnectorError):
        CONNECTOR.invoke(LIST_ISSUES, {"owner": "octo-org", "repo": "acps-demo"})


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"owner": "octo-org"},
        {"repo": "acps-demo"},
        {"owner": "", "repo": "acps-demo"},
        {"owner": "../evil", "repo": "acps-demo"},
        {"owner": "octo-org", "repo": "acps/demo"},
        {"owner": "octo-org", "repo": "acps-demo", "state": "merged"},
        {"owner": "octo-org", "repo": "acps-demo", "limit": 0},
        {"owner": "octo-org", "repo": "acps-demo", "limit": 101},
        {"owner": "octo-org", "repo": "acps-demo", "limit": True},
        {"owner": "octo-org", "repo": "acps-demo", "extra": 1},
        "not a dict",
        None,
    ],
)
def test_list_issues_invalid_payloads_are_rejected(monkeypatch, http_server, payload):
    server = http_server(lambda n, r: (200, []))
    _configure(monkeypatch, server)

    with pytest.raises(ConnectorInputError):
        CONNECTOR.invoke(LIST_ISSUES, payload)

    assert server.requests == []


def test_http_failure_is_reported_without_leaking_the_token(monkeypatch, http_server):
    server = http_server(lambda n, r: (403, {"message": "API rate limit exceeded"}))
    _configure(monkeypatch, server, token="ghp_super_secret_token")

    with pytest.raises(ConnectorError) as excinfo:
        CONNECTOR.invoke(SEARCH, {"query": "sqlite"})

    message = str(excinfo.value)
    assert "HTTP 403" in message
    assert "ghp_super_secret_token" not in message


def test_redirect_is_not_followed(monkeypatch, http_server):
    server = http_server(lambda n, r: (302, {"items": [], "total_count": 0}))
    _configure(monkeypatch, server)

    with pytest.raises(ConnectorError):
        CONNECTOR.invoke(SEARCH, {"query": "sqlite"})

    assert len(server.requests) == 1


def test_missing_token_is_capability_unavailable(monkeypatch, http_server):
    server = http_server(lambda n, r: (200, {"items": [], "total_count": 0}))
    _configure(monkeypatch, server)
    monkeypatch.delenv("GITHUB_TOKEN")

    with pytest.raises(ConnectorUnavailableError) as excinfo:
        CONNECTOR.invoke(SEARCH, {"query": "sqlite"})

    assert excinfo.value.code == "CAPABILITY_UNAVAILABLE"
    assert str(excinfo.value).startswith("CAPABILITY_UNAVAILABLE:")
    assert server.requests == []


def test_plain_http_to_a_non_loopback_api_url_is_rejected(monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", TOKEN)
    monkeypatch.setenv("GITHUB_API_URL", "http://api.github.example.invalid")

    with pytest.raises(ConnectorUnavailableError):
        CONNECTOR.invoke(SEARCH, {"query": "sqlite"})


def test_unknown_capability_is_rejected(monkeypatch, http_server):
    server = http_server(lambda n, r: (200, []))
    _configure(monkeypatch, server)

    with pytest.raises(ConnectorInputError):
        CONNECTOR.invoke("deerflow.github.not_a_capability", {})

    assert server.requests == []
