# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project aims to follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.3.0] - 2026-12-26

### Added

- `search_sonar_issues_in_projects` accepts `issueStatuses`, a comma-separated
  list of `OPEN`, `CONFIRMED`, `FALSE_POSITIVE`, `ACCEPTED`, `FIXED`,
  `DEFERRED` (SonarCloud only) and `IN_SANDBOX` (SonarQube Server only), or `ALL`
  on its own for every status. Other values are rejected before a request is
  sent. SonarQube Server older than 10.4 ignores this filter.
- Issues returned by `search_sonar_issues_in_projects` include `issueStatus`
  and `resolution`, so a fixed issue can be told from an accepted one or a
  false positive.

### Changed

- **Changed default:** `search_sonar_issues_in_projects` now returns and counts
  only unresolved issues (`OPEN`, `CONFIRMED`). It used to mix in resolved and
  closed issues with no way to filter them. Pass `issueStatuses="ALL"` for the
  previous results.

## [0.2.2] - 2026-12-10

### Added

- Python 3.15 is supported and tested in CI.

### Changed

- The lockfile moves to pydantic 2.14.4, pydantic-core 2.50.5, rpds-py 2026.9.1
  and cffi 2.1.1, which ship Python 3.15
  wheels.

## [0.2.1] - 2026-09-25

### Fixed

- Tool failures report their reason again under mcp 2.1 and later. The SDK
  now reports any exception other than `ToolError` as the generic
  `Error executing tool <name>`, which hid a missing token or organization,
  rejected arguments, HTTP errors from SonarCloud, and unreachable hosts.
  Anticipated failures (`ValueError`, `httpx.HTTPError`, `OSError`) are now
  re-raised as `ToolError` at the tool boundary; other exceptions keep the
  SDK's crash handling. Calling a tool function directly now raises
  `ToolError` with the original exception as `__cause__`. HTTP errors now
  carry SonarCloud's own `errors[].msg` text instead of only the status
  line. The dev lockfile now resolves mcp 2.2.0 so the test suite exercises
  it.

### Changed

- Narrowed the SDK dependency from `mcp>=2.0.0,<3` to `mcp>=2.2.0,<2.3`.
  Fresh installs ignore `uv.lock` and resolve the newest version allowed, so
  mcp 2.1.0 reached users untested and hid tool error messages. The cap now
  admits only the minor the test suite runs against; raise it deliberately
  after testing the next one.
- Dev tooling: CI now runs `ruff check src tests` in the test and publish
  workflows (previously no linter ran in CI; ruff was only a manual
  RELEASING.md gate), and the tree was moved to ruff 0.16's widened default
  rule set, with ruff capped to the 0.16 minor (`ruff>=0.16,<0.17`) so
  relocks cannot change lint behavior silently. Code modernized accordingly
  (PEP 604 optionals, sorted imports, combined `with` statements); no
  behavior changes and no rule opt-outs needed.

## [0.2.0] - 2026-08-03

### Changed

- Ported the server from the MCP Python SDK's v1 `FastMCP` API to the v2 `MCPServer` API (`from mcp.server.mcpserver import MCPServer`). SDK 2.0.0 removed `mcp.server.fastmcp` outright, so 0.1.4 had to pin below 2; this release runs on the current SDK instead of holding it back.
- The dependency is now `mcp>=2.0.0,<3`. The cap is deliberate: 2.0.0 removed the entire high-level API surface this server was built on, and an unbounded requirement is exactly what broke every install when it shipped. `<3` keeps the next major rewrite from doing the same.
- `serverInfo.version` now reports this package's version. Under v1 it reported the *SDK* version (for example `1.29.0`), which was misleading; SDK 2 defaults it to an empty string, so the real version is now passed explicitly.
- The MCP tool surface is unchanged: `tools/list` is byte-identical to 0.1.4 across all 15 tools, verified by diffing the built wheel's output against a 0.1.4 baseline.

## [0.1.4] - 2026-08-03

### Changed

- README install and client-configuration examples now use `uvx mcp-sonarcloud@latest` (and `uv tool install mcp-sonarcloud@latest`). Without `@latest`, `uvx` reuses a previously cached tool environment, so existing users would keep running the broken pre-0.1.4 resolve and never pick up the SDK fix below.

### Fixed

- Constrained the MCP Python SDK dependency to `mcp>=1.10.0,<2`. The SDK's 2.0.0 release (2026-07-28) removed `mcp.server.fastmcp`, which this server imports, so any fresh install resolving to 2.x crashed on startup with `ModuleNotFoundError: No module named 'mcp.server.fastmcp'` and the server never connected. The previous floor of `>=1.0.0` was also wrong in the other direction: `mcp.server.fastmcp` only appeared in 1.2.0, and FastMCP only emits `outputSchema` / structured content from 1.10.0, so older 1.x resolves either crashed identically or started with the tools' declared output schemas silently missing. The committed `uv.lock` pinned the SDK at 1.27.0, so `uv sync` and local development were unaffected; the break reached only installs that resolve fresh from PyPI. CI would have caught it — the `package-smoke` job builds the wheel and resolves it from the index, bypassing the lock — but no run happened on `main` between the SDK 2.0.0 release and this change. The cap stays until the server is ported to the 2.x API.

## [0.1.3] - 2026-04-03

### Added

- Added Ruff and `ty` as supported development checks for the packaged `src/` tree.
- Added a repo-specific `AGENTS.md` contributor guide covering layout, commands, and configuration expectations.

### Changed

- Reworked `RELEASING.md` into an evergreen release checklist with explicit validation, tagging, and publish steps.

## [0.1.2] - 2026-03-29

### Added

- Root `CHANGELOG.md` using the Keep a Changelog format and seeded package history.

### Changed

- `project.urls.Changelog` now points to the in-repo changelog instead of the generic GitHub releases page.
- The release flow now treats changelog maintenance as a required step and reuses changelog sections for GitHub release notes.

## [0.1.1] - 2026-03-29

### Added

- Exposed `__version__` from installed package metadata for runtime and CLI consistency.

### Changed

- Standardized the sample-config replacement flag on `--overwrite`.
- Strengthened the publish workflow with explicit release gating before PyPI upload.
- Updated GitHub Actions dependencies to Node 24-ready versions.

## [0.1.0] - 2026-03-28

### Added

- Initial PyPI release for `uvx mcp-sonarcloud`.
- Package-native bootstrap commands for `--write-sample-config` and `--print-paths`.
- Trusted PyPI publishing with GitHub Actions and manual `pypi` environment approval.
- Wheel and source-distribution smoke tests for packaged installs.
