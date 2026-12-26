"""Install mcp-sonarcloud from PyPI the way users do, and use it over MCP.

A new release of a dependency can break the published package without a change
in this repository. The other checks have no scheduled run, and they do not use
the server over MCP from an installed package.

A web server on this machine stands in for SonarCloud.
"""

from __future__ import annotations

import contextlib
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import tomllib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

TOKEN = "made-up-token"
TIMEOUT_S = 120
ANSWER = {
    "components": [{"key": "p1", "name": "From the service"}],
    "paging": {"pageIndex": 1, "pageSize": 100, "total": 1},
}

# The path, the parameters and the Authorization header of each request.
REQUESTS: list[tuple[str, dict[str, str], str | None]] = []


class Service(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        url = urlsplit(self.path)
        REQUESTS.append(
            (url.path, dict(parse_qsl(url.query)), self.headers["Authorization"])
        )
        body = json.dumps(ANSWER).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_args: object) -> None:
        pass


def ask(server: subprocess.Popen[str], number: int, method: str, params: dict) -> dict:
    """Send one MCP request and wait for its answer."""
    message = {"jsonrpc": "2.0", "id": number, "method": method, "params": params}
    print(json.dumps(message), file=server.stdin, flush=True)
    for line in server.stdout:
        answer = json.loads(line)
        if answer.get("id") == number:
            assert "result" in answer, answer
            return answer["result"]
    raise SystemExit(f"The server ended without answering {method}.")


def stop(server: subprocess.Popen[str]) -> None:
    """Stop uvx and the server that it started, which outlives a killed uvx."""
    # macOS reports a group that has ended already as a missing permission.
    with contextlib.suppress(ProcessLookupError, PermissionError):
        os.killpg(server.pid, signal.SIGKILL)


def check(command: str, python: str, home: Path, url: str) -> None:
    run = [
        *("uvx", "--refresh", "--isolated", "--python", python),
        *("--from", "mcp-sonarcloud", command),
        *("--config-dir", f"{home}/config"),
        *("--state-dir", f"{home}/state"),
        *("--cache-dir", f"{home}/cache"),
    ]
    env = os.environ | {"SONARCLOUD_TOKEN": TOKEN, "SONARCLOUD_URL": url}
    # It would replace the organization of the config file.
    env.pop("SONARCLOUD_ORGANIZATION", None)
    subprocess.run([*run, "--write-sample-config"], env=env, check=True)
    config = tomllib.loads((home / "config" / "config.toml").read_text())

    REQUESTS.clear()
    server = subprocess.Popen(
        run,
        env=env,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    # Ends the wait for an answer that never comes: `ask` fails on the closed pipe.
    timer = threading.Timer(TIMEOUT_S, stop, [server])
    timer.start()
    try:
        client = {"name": "published-package-check", "version": "1"}
        started = ask(
            server,
            1,
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": client,
            },
        )
        ready = {"jsonrpc": "2.0", "method": "notifications/initialized"}
        print(json.dumps(ready), file=server.stdin, flush=True)
        tools = {tool["name"] for tool in ask(server, 2, "tools/list", {})["tools"]}
        assert "search_my_sonarqube_projects" in tools, tools
        result = ask(
            server,
            3,
            "tools/call",
            {"name": "search_my_sonarqube_projects", "arguments": {}},
        )
    finally:
        timer.cancel()
        stop(server)
        server.wait()
    assert not result.get("isError"), result
    assert result["structuredContent"] == {
        "projects": ANSWER["components"],
        "paging": ANSWER["paging"],
    }, result
    assert json.loads(result["content"][0]["text"]) == result["structuredContent"]
    assert REQUESTS == [
        (
            "/api/components/search",
            {"p": "1", "organization": config["organization"]},
            f"Bearer {TOKEN}",
        )
    ], REQUESTS
    version = started["serverInfo"]["version"]
    print(f"{command} {version} on Python {python}: {len(tools)} tools, works")


def main() -> None:
    service = ThreadingHTTPServer(("127.0.0.1", 0), Service)
    threading.Thread(target=service.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{service.server_port}"
    for command in ("mcp-sonarcloud",):
        with tempfile.TemporaryDirectory() as home:
            check(command, sys.argv[1], Path(home), url)


if __name__ == "__main__":
    main()
