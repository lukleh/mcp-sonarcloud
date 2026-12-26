# MCP SonarCloud Server

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)

Lets an AI assistant such as Claude Code or Codex work with the results of SonarCloud or a self-hosted
SonarQube, for example while it fixes the findings on your pull request. It is an MCP (Model Context
Protocol) server.

Ask, for example:

- "What issues does SonarCloud report on pull request 123 of `my-project`, and how do I fix them?"
- "Why does the quality gate of `my-project` fail?"
- "Which security hotspots in `my-project` still need a review?"

It covers projects and their files, issues with their history, quality gates, and security hotspots.

Everything is read-only except `change_hotspot_status`, which marks a security hotspot as reviewed
or to review. Other changes, such as editing issues or quality gates, are left out on purpose, so
that an agent cannot make them unreviewed.

## Quick start

You need [uv](https://github.com/astral-sh/uv) and a SonarCloud token (avatar → **My Account** →
**Security**). SonarCloud shows a new token only once.

1. Write a sample config to `~/.config/lukleh/mcp-sonarcloud/config.toml`:

   ```bash
   uvx mcp-sonarcloud@latest --write-sample-config
   ```

   `@latest` matters: without it, `uvx` can keep running an old cached release.

2. In that file, replace the sample `organization` with your own key, the last part of
   `https://sonarcloud.io/organizations/YOUR-ORG-KEY`.

3. Add the server to your MCP client and restart the client:

   ```bash
   claude mcp add sonarcloud --scope user -e SONARCLOUD_TOKEN=your-token-here -- uvx mcp-sonarcloud@latest
   ```

   ```bash
   codex mcp add sonarcloud --env SONARCLOUD_TOKEN=your-token-here -- uvx mcp-sonarcloud@latest
   ```

The token is read only from `SONARCLOUD_TOKEN`, never from the config file. `uvx
mcp-sonarcloud@latest --help` lists the command-line options.

## Self-hosted SonarQube

Set `base_url` to your server and use a token from that server, because the token is sent there.
Delete the `organization` line, because SonarQube Server has no organizations. The tool for issue
authors needs one, and so do all quality gate tools except the status check, so these do not work
there.

The issue status filter needs SonarQube Server 10.4 or newer. Older servers ignore it, so issue
searches also return resolved and closed issues.

## Development

```bash
uv sync --extra dev
uv run pytest -q
```

Releases are described in [RELEASING.md](https://github.com/lukleh/mcp-sonarcloud/blob/main/RELEASING.md).

## License

MIT
