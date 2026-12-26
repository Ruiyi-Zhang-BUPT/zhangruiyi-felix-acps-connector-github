# Two-axis code review — zhangruiyi-felix-acps-connector-github

Fixed point: the initial commit (`HEAD`), so the reviewed change set is the whole tree. This pass ran after the TDD green state.
Method: two fresh-context reviewers, Standards axis and Spec axis, reviewed independently; findings were aggregated here without reranking across axes. Both reviewers verified the manifests load through `load_manifests(..., aic_salt="0x1234")`, `capabilities()` equals the manifest, the test counts, and the clean tree.

## Standards

- Hard violations: none.
- Cross-cutting (J13): `_NoRedirect`, the urllib request block, `_LOOPBACK_HOSTS` and the three exception classes are near-verbatim across the HTTP repos. Accepted trade-off: independent repos must be installable/versioned alone; the safety logic is small and covered by the same tests in each repo.
- Low real bug (fixed): same `_limit` huge digit-string crash as hubspot. Fixed with a 6-digit cap and a regression test (`docs/evidence/red-limit-edge.txt` -> 42 passed).
- Also fixed from review: manifest description said `stars` while the returned key is `stargazers_count` (manifest sha is now d33b22d9...); README/spec note that one page with PRs filtered may return fewer than `limit` issues.
- Judgement calls: J9 explicit `limit: null` silently becomes the default; J10 (fixed) description key name; J11 one page only, PR filtering may return fewer than limit (now documented); J12 `_safe_name` validates but returns its argument unchanged. Left as-is.
- Verdict: **PASS** (0 hard violations, 1 low real bug fixed).

## Spec

- Missing/partial requirements: none.
- Scope creep: extra `list_issues` capability (allowed by "at least search_repositories") and optional `GITHUB_API_URL` — accepted as benign/spec'd.
- Implemented wrong: none; numeric-string limit tolerance documented.
- Doc-accuracy findings fixed: loader command path; manifest `stars` -> `stargazers_count`; ticket 03 HTTP 500 untested (now HTTP 403 与 302); acceptance auth wording; one-page PR-filter note.
- Verdict: **PASS**.

## Summary

Standards: 0 hard violations; 2 low real bugs across the five repos (hubspot, github `_limit`), both fixed with regression tests. Spec: 0 missing mandatory requirements; only documentation/verification-command accuracy findings, all fixed.
