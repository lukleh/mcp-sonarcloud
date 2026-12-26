# MCP SonarCloud Server

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![MCP](https://img.shields.io/badge/MCP-2.0+-green.svg)](https://modelcontextprotocol.io)

An MCP (Model Context Protocol) server for SonarCloud and self-hosted SonarQube: projects, issues,
quality gates and security hotspots.

Everything is read-only except `change_hotspot_status`, which marks a security hotspot as reviewed
or to review. Other changes, such as editing issues or quality gates, are left out on purpose, so
that an agent cannot make them unreviewed.

## Quick start

You need [uv](https://github.com/astral-sh/uv) and a SonarCloud token (avatar → **My Account** →
**Security**).

1. Write a sample config to `~/.config/lukleh/mcp-sonarcloud/config.toml`:

   ```bash
   uvx mcp-sonarcloud@latest --write-sample-config
   ```

   `@latest` matters: without it, `uvx` can keep running an old cached release.

2. Set `organization` in that file. It is the last part of
   `https://sonarcloud.io/organizations/YOUR-ORG-KEY`. The quality gate tools (other than the
   status check) and `list_issue_authors` need it.

3. Add the server to your MCP client and restart the client:

   ```bash
   claude mcp add sonarcloud --scope user -e SONARCLOUD_TOKEN=your-token-here -- uvx mcp-sonarcloud@latest
   ```

   ```bash
   codex mcp add sonarcloud --env SONARCLOUD_TOKEN=your-token-here -- uvx mcp-sonarcloud@latest
   ```

The token is read only from `SONARCLOUD_TOKEN`, never from the config file.
`SONARCLOUD_ORGANIZATION`, `SONARCLOUD_URL` and `SONARCLOUD_TIMEOUT_SEC` override the file.
`uvx mcp-sonarcloud@latest --help` lists the command-line options.

## Self-hosted SonarQube

Set `base_url` to your server. The issue status filter needs SonarQube Server 10.4 or newer. Older
servers ignore it, so issue searches also return resolved and closed issues.

## Development

```bash
uv sync --extra dev
uv run pytest -q
```

The hotspot endpoints had little public documentation, so their parameters were taken from the
source of SonarLint Core. It calls the `.protobuf` variants of search and show; this server calls the JSON ones.

Releases are described in [RELEASING.md](RELEASING.md).

## License

MIT
