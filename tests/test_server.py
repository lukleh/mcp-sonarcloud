"""Tests for MCP SonarCloud server."""

import os
from importlib.metadata import version
from pathlib import Path
from unittest.mock import patch

import pytest
from mcp.client import Client
from mcp.server.mcpserver.exceptions import ToolError


def test_package_version_matches_distribution_metadata():
    """The module should expose the installed distribution version."""
    from mcp_sonarcloud import __version__

    assert __version__ == version("mcp-sonarcloud")


@pytest.fixture(autouse=True)
def isolate_runtime_dirs(tmp_path, monkeypatch):
    """Keep tests isolated from any real home-directory config."""
    config_dir = tmp_path / "config"
    state_dir = tmp_path / "state"
    cache_dir = tmp_path / "cache"
    config_dir.mkdir()
    state_dir.mkdir()
    cache_dir.mkdir()

    monkeypatch.setenv("MCP_SONARCLOUD_CONFIG_DIR", str(config_dir))
    monkeypatch.setenv("MCP_SONARCLOUD_STATE_DIR", str(state_dir))
    monkeypatch.setenv("MCP_SONARCLOUD_CACHE_DIR", str(cache_dir))
    return {
        "config_dir": config_dir,
        "state_dir": state_dir,
        "cache_dir": cache_dir,
    }


@pytest.fixture
def mock_env():
    """Mock environment variables for testing."""
    with patch.dict(
        os.environ,
        {
            "SONARCLOUD_TOKEN": "test-token",
            "SONARCLOUD_ORGANIZATION": "test-org",
            "SONARCLOUD_URL": "https://sonarcloud.io",
        },
    ):
        yield


def test_get_config(mock_env):
    """Test configuration loading from environment."""
    from mcp_sonarcloud.server import get_config

    config = get_config()

    assert config["token"] == "test-token"
    assert config["organization"] == "test-org"
    assert config["base_url"] == "https://sonarcloud.io"
    assert config["timeout_sec"] == 30.0


def test_get_config_from_files(isolate_runtime_dirs, monkeypatch):
    """Test configuration loading from config.toml plus environment token."""
    from mcp_sonarcloud.server import get_config

    config_dir = isolate_runtime_dirs["config_dir"]
    state_dir = isolate_runtime_dirs["state_dir"]
    cache_dir = isolate_runtime_dirs["cache_dir"]

    (config_dir / "config.toml").write_text(
        'base_url = "https://sonarqube.example.com"\n'
        'organization = "file-org"\n'
        "timeout_sec = 45\n",
        encoding="utf-8",
    )

    monkeypatch.setenv("MCP_SONARCLOUD_CONFIG_DIR", str(config_dir))
    monkeypatch.setenv("MCP_SONARCLOUD_STATE_DIR", str(state_dir))
    monkeypatch.setenv("MCP_SONARCLOUD_CACHE_DIR", str(cache_dir))
    monkeypatch.setenv("SONARCLOUD_TOKEN", "env-token")
    monkeypatch.delenv("SONARCLOUD_ORGANIZATION", raising=False)
    monkeypatch.delenv("SONARCLOUD_URL", raising=False)
    monkeypatch.delenv("SONARCLOUD_TIMEOUT_SEC", raising=False)

    config = get_config()

    assert config["token"] == "env-token"
    assert config["organization"] == "file-org"
    assert config["base_url"] == "https://sonarqube.example.com"
    assert config["timeout_sec"] == 45.0


def test_get_config_prefers_environment_over_file_config(isolate_runtime_dirs, monkeypatch):
    """Environment values should override config.toml."""
    from mcp_sonarcloud.server import get_config

    config_dir = isolate_runtime_dirs["config_dir"]

    (config_dir / "config.toml").write_text(
        'organization = "file-org"\n'
        'base_url = "https://file.example.com"\n'
        "timeout_sec = 45\n",
        encoding="utf-8",
    )

    monkeypatch.setenv("SONARCLOUD_TOKEN", "env-token")
    monkeypatch.setenv("SONARCLOUD_ORGANIZATION", "env-org")
    monkeypatch.setenv("SONARCLOUD_URL", "https://env.example.com")
    monkeypatch.setenv("SONARCLOUD_TIMEOUT_SEC", "60")

    config = get_config()

    assert config["token"] == "env-token"
    assert config["organization"] == "env-org"
    assert config["base_url"] == "https://env.example.com"
    assert config["timeout_sec"] == 60.0


def test_get_config_missing_token(isolate_runtime_dirs):
    """Test configuration fails without token."""
    from mcp_sonarcloud.server import get_config

    with patch.dict(
        os.environ,
        {
            "MCP_SONARCLOUD_CONFIG_DIR": str(isolate_runtime_dirs["config_dir"]),
            "MCP_SONARCLOUD_STATE_DIR": str(isolate_runtime_dirs["state_dir"]),
            "MCP_SONARCLOUD_CACHE_DIR": str(isolate_runtime_dirs["cache_dir"]),
        },
        clear=True,
    ), pytest.raises(ValueError, match="SONARCLOUD_TOKEN"):
        get_config()


def test_write_sample_config_creates_runtime_dirs_and_file(isolate_runtime_dirs):
    """Sample config bootstrap should create package runtime directories."""
    from mcp_sonarcloud.runtime_paths import resolve_runtime_paths
    from mcp_sonarcloud.server import SAMPLE_CONFIG_TOML, write_sample_config

    runtime_paths = resolve_runtime_paths()
    written_path = write_sample_config(runtime_paths)

    assert written_path == runtime_paths.config_file
    assert runtime_paths.config_dir.is_dir()
    assert runtime_paths.state_dir.is_dir()
    assert runtime_paths.cache_dir.is_dir()
    assert written_path.read_text(encoding="utf-8") == SAMPLE_CONFIG_TOML


def test_sample_config_matches_example_file():
    """The embedded sample config should stay in sync with config.toml.example."""
    from mcp_sonarcloud.server import SAMPLE_CONFIG_TOML

    example_path = Path(__file__).resolve().parents[1] / "config.toml.example"

    assert SAMPLE_CONFIG_TOML == example_path.read_text(encoding="utf-8")


def test_write_sample_config_requires_overwrite_to_replace(isolate_runtime_dirs):
    """Existing config files should be preserved unless overwrite is requested."""
    from mcp_sonarcloud.runtime_paths import resolve_runtime_paths
    from mcp_sonarcloud.server import write_sample_config

    runtime_paths = resolve_runtime_paths()
    runtime_paths.config_dir.mkdir(parents=True, exist_ok=True)
    runtime_paths.config_file.write_text('organization = "existing"\n', encoding="utf-8")

    with pytest.raises(FileExistsError, match="already exists"):
        write_sample_config(runtime_paths)


def test_write_sample_config_overwrite_replaces_existing_file(isolate_runtime_dirs):
    """Overwrite mode should replace an existing config file with the sample."""
    from mcp_sonarcloud.runtime_paths import resolve_runtime_paths
    from mcp_sonarcloud.server import SAMPLE_CONFIG_TOML, write_sample_config

    runtime_paths = resolve_runtime_paths()
    runtime_paths.config_dir.mkdir(parents=True, exist_ok=True)
    runtime_paths.config_file.write_text('organization = "existing"\n', encoding="utf-8")

    write_sample_config(runtime_paths, overwrite=True)

    assert runtime_paths.config_file.read_text(encoding="utf-8") == SAMPLE_CONFIG_TOML


def test_main_write_sample_config_and_print_paths_together(
    isolate_runtime_dirs, monkeypatch, capsys
):
    """The CLI should support bootstrapping config and printing paths in one run."""
    import sys

    from mcp_sonarcloud import server

    config_dir = isolate_runtime_dirs["config_dir"]
    state_dir = isolate_runtime_dirs["state_dir"]
    cache_dir = isolate_runtime_dirs["cache_dir"]
    monkeypatch.setattr(server, "_RUNTIME_PATHS", None)

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "mcp-sonarcloud",
            "--config-dir",
            str(config_dir),
            "--state-dir",
            str(state_dir),
            "--cache-dir",
            str(cache_dir),
            "--write-sample-config",
            "--print-paths",
        ],
    )
    monkeypatch.setattr(
        server.mcp,
        "run",
        lambda: pytest.fail("mcp.run should not be reached when only printing setup info"),
    )

    server.main()

    output = capsys.readouterr().out

    assert f"Wrote sample config to {config_dir / 'config.toml'}" in output
    assert f"config_dir={config_dir}" in output
    assert f"state_dir={state_dir}" in output
    assert f"cache_dir={cache_dir}" in output
    assert f"config_file={config_dir / 'config.toml'}" in output
    assert (config_dir / "config.toml").read_text(encoding="utf-8") == server.SAMPLE_CONFIG_TOML


def test_main_rejects_overwrite_without_write_sample_config(monkeypatch):
    """Overwrite should only be accepted together with sample-config bootstrap."""
    import sys

    from mcp_sonarcloud import server

    monkeypatch.setattr(
        sys,
        "argv",
        [
            "mcp-sonarcloud",
            "--overwrite",
        ],
    )

    with pytest.raises(SystemExit):
        server.main()


@pytest.mark.asyncio
async def test_search_projects(mock_env, httpx_mock):
    """Test search_my_sonarqube_projects tool."""
    from mcp_sonarcloud.server import search_my_sonarqube_projects

    # Mock the API response
    httpx_mock.add_response(
        url="https://sonarcloud.io/api/components/search?p=1&organization=test-org",
        json={
            "components": [
                {"key": "project1", "name": "Project 1"},
                {"key": "project2", "name": "Project 2"},
            ],
            "paging": {"pageIndex": 1, "pageSize": 100, "total": 2},
        },
    )

    result = await search_my_sonarqube_projects(page="1")

    assert len(result.projects) == 2
    assert result.projects[0].key == "project1"
    assert result.projects[0].name == "Project 1"
    assert result.paging.total == 2


@pytest.mark.asyncio
async def test_show_component(mock_env, httpx_mock):
    """Test show_component tool."""
    from mcp_sonarcloud.server import show_component

    httpx_mock.add_response(
        url="https://sonarcloud.io/api/components/show?component=project1&organization=test-org",
        json={"component": {"key": "project1", "name": "Project 1"}},
    )

    result = await show_component(component="project1")

    assert result["component"]["key"] == "project1"


@pytest.mark.asyncio
async def test_component_tree(mock_env, httpx_mock):
    """Test component_tree tool with qualifiers and sorting."""
    from mcp_sonarcloud.server import component_tree

    httpx_mock.add_response(
        url=(
            "https://sonarcloud.io/api/components/tree?component=project1&p=2&ps=50"
            "&qualifiers=FIL,UTS&strategy=children&s=name,path&asc=true&organization=test-org"
        ),
        json={"components": [], "paging": {"pageIndex": 2, "pageSize": 50, "total": 0}},
    )

    result = await component_tree(
        component="project1",
        p=2,
        ps=50,
        qualifiers=["FIL", "UTS"],
        strategy="children",
        sort_fields=["name", "path"],
        asc=True,
    )

    assert result["components"] == []


@pytest.mark.asyncio
async def test_search_hotspots(mock_env, httpx_mock):
    """Test search_hotspots tool."""
    from mcp_sonarcloud.server import search_hotspots

    # Mock the API response - organization is added automatically
    httpx_mock.add_response(
        url="https://sonarcloud.io/api/hotspots/search?projectKey=test-project&p=1&ps=100&organization=test-org",
        json={
            "hotspots": [
                {
                    "key": "AX123",
                    "component": "test.java",
                    "message": "Test hotspot",
                    "status": "TO_REVIEW",
                    "line": 10,
                },
            ],
            "paging": {"pageIndex": 1, "pageSize": 100, "total": 1},
        },
    )

    result = await search_hotspots(projectKey="test-project")

    assert len(result["hotspots"]) == 1
    assert result["hotspots"][0]["key"] == "AX123"
    assert result["paging"]["total"] == 1


@pytest.mark.asyncio
async def test_show_hotspot(mock_env, httpx_mock):
    """Test show_hotspot tool."""
    from mcp_sonarcloud.server import show_hotspot

    # Mock the API response - organization is added automatically
    httpx_mock.add_response(
        url="https://sonarcloud.io/api/hotspots/show?hotspot=AX123&organization=test-org",
        json={
            "key": "AX123",
            "message": "Test hotspot",
            "component": {"key": "test.java", "path": "src/test.java"},
            "status": "TO_REVIEW",
            "author": "user@example.com",
            "rule": {"key": "java:S123", "name": "Test Rule"},
            "canChangeStatus": True,
        },
    )

    result = await show_hotspot(hotspot="AX123")

    assert result.key == "AX123"
    assert result.status == "TO_REVIEW"
    assert result.canChangeStatus is True


@pytest.mark.asyncio
async def test_change_hotspot_status(mock_env, httpx_mock):
    """Test change_hotspot_status tool."""
    from mcp_sonarcloud.server import change_hotspot_status

    # Mock the API response
    httpx_mock.add_response(
        url="https://sonarcloud.io/api/hotspots/change_status?organization=test-org",
        method="POST",
        json={},
    )

    result = await change_hotspot_status(
        hotspot="AX123", status="REVIEWED", resolution="SAFE"
    )

    assert result["success"] is True
    assert "AX123" in result["message"]


@pytest.mark.asyncio
async def test_change_hotspot_status_requires_resolution_for_reviewed(mock_env):
    """Reviewed hotspots must include a resolution before hitting the API."""
    from mcp_sonarcloud.server import change_hotspot_status

    with pytest.raises(ToolError, match="resolution is required"):
        await change_hotspot_status(hotspot="AX123", status="REVIEWED")


@pytest.mark.asyncio
async def test_change_hotspot_status_rejects_invalid_resolution(mock_env):
    """Reviewed hotspots should reject unsupported resolution values."""
    from mcp_sonarcloud.server import change_hotspot_status

    with pytest.raises(ToolError, match="resolution must be one of"):
        await change_hotspot_status(
            hotspot="AX123",
            status="REVIEWED",
            resolution="GARBAGE",
        )


@pytest.mark.asyncio
async def test_change_hotspot_status_rejects_invalid_status(mock_env):
    """Hotspot status should be validated at the MCP boundary."""
    from mcp_sonarcloud.server import change_hotspot_status

    with pytest.raises(ToolError, match="status must be one of"):
        await change_hotspot_status(hotspot="AX123", status="BROKEN")


@pytest.mark.asyncio
async def test_list_issue_authors(mock_env, httpx_mock):
    """Test list_issue_authors tool."""
    from mcp_sonarcloud.server import list_issue_authors

    httpx_mock.add_response(
        url=(
            "https://sonarcloud.io/api/issues/authors?ps=50&project=test-project"
            "&q=dev&organization=test-org"
        ),
        json={"authors": ["dev@example.com"], "paging": {"pageIndex": 1, "pageSize": 50, "total": 1}},
    )

    result = await list_issue_authors(project="test-project", q="dev", ps=50)

    assert result["authors"] == ["dev@example.com"]


@pytest.mark.asyncio
async def test_get_issue_changelog(mock_env, httpx_mock):
    """Test get_issue_changelog tool."""
    from mcp_sonarcloud.server import get_issue_changelog

    httpx_mock.add_response(
        url="https://sonarcloud.io/api/issues/changelog?issue=AX123&organization=test-org",
        json={"changelog": [{"author": "dev", "diffs": []}]},
    )

    result = await get_issue_changelog(issue="AX123")

    assert result["changelog"][0]["author"] == "dev"


@pytest.mark.asyncio
async def test_list_issue_tags(mock_env, httpx_mock):
    """Test list_issue_tags tool."""
    from mcp_sonarcloud.server import list_issue_tags

    httpx_mock.add_response(
        url=(
            "https://sonarcloud.io/api/issues/tags?ps=25&project=test-project"
            "&q=security&organization=test-org"
        ),
        json={"tags": ["security", "ai"], "paging": {"pageIndex": 1, "pageSize": 25, "total": 2}},
    )

    result = await list_issue_tags(project="test-project", q="security", ps=25)

    assert "security" in result["tags"]


@pytest.mark.asyncio
async def test_list_quality_gates(mock_env, httpx_mock):
    """Test list_quality_gates tool."""
    from mcp_sonarcloud.server import list_quality_gates

    httpx_mock.add_response(
        url="https://sonarcloud.io/api/qualitygates/list?organization=test-org",
        json={"qualitygates": [{"id": 1, "name": "Sonar way"}]},
    )

    result = await list_quality_gates()

    assert result["qualitygates"][0]["name"] == "Sonar way"


@pytest.mark.asyncio
async def test_show_quality_gate(mock_env, httpx_mock):
    """Test show_quality_gate tool by name."""
    from mcp_sonarcloud.server import show_quality_gate

    httpx_mock.add_response(
        url=(
            "https://sonarcloud.io/api/qualitygates/show?name=Sonar+way"
            "&organization=test-org"
        ),
        json={"id": 9, "name": "Sonar way", "conditions": []},
    )

    result = await show_quality_gate(name="Sonar way")

    assert result["id"] == 9


@pytest.mark.asyncio
async def test_show_quality_gate_requires_identifier(mock_env):
    """Ensure show_quality_gate validates input."""
    from mcp_sonarcloud.server import show_quality_gate

    with pytest.raises(ToolError):
        await show_quality_gate()


@pytest.mark.asyncio
async def test_search_quality_gates(mock_env, httpx_mock):
    """Test search_quality_gates tool."""
    from mcp_sonarcloud.server import search_quality_gates

    httpx_mock.add_response(
        url=(
            "https://sonarcloud.io/api/qualitygates/search?gateId=9&page=1"
            "&pageSize=50&selected=true&organization=test-org"
        ),
        json={"results": [{"key": "project1"}], "paging": {"pageIndex": 1}},
    )

    result = await search_quality_gates(gateId=9, pageSize=50, selected=True)

    assert result["results"][0]["key"] == "project1"


@pytest.mark.asyncio
async def test_get_quality_gate_by_project(mock_env, httpx_mock):
    """Test get_quality_gate_by_project tool."""
    from mcp_sonarcloud.server import get_quality_gate_by_project

    httpx_mock.add_response(
        url="https://sonarcloud.io/api/qualitygates/get_by_project?project=test-project&organization=test-org",
        json={"qualityGate": {"id": 9, "name": "Sonar way"}},
    )

    result = await get_quality_gate_by_project(project="test-project")

    assert result["qualityGate"]["name"] == "Sonar way"


# Missing tool tests


@pytest.mark.asyncio
async def test_search_sonar_issues_in_projects(mock_env, httpx_mock):
    """Test search_sonar_issues_in_projects tool."""
    from mcp_sonarcloud.server import search_sonar_issues_in_projects

    httpx_mock.add_response(
        url=(
            "https://sonarcloud.io/api/issues/search?p=1&ps=50"
            "&projects=project1,project2&pullRequest=123"
            "&impactSeverities=HIGH,BLOCKER&issueStatuses=OPEN,CONFIRMED"
            "&organization=test-org"
        ),
        json={
            "issues": [
                {
                    "key": "AY123",
                    "rule": "java:S1234",
                    "severity": "HIGH",
                    "component": "project1:src/Main.java",
                    "message": "Test issue",
                    "line": 42,
                    "status": "OPEN",
                    "type": "BUG",
                },
            ],
            "total": 1,
            "paging": {"pageIndex": 1, "pageSize": 50, "total": 1},
        },
    )

    result = await search_sonar_issues_in_projects(
        projects=["project1", "project2"],
        pullRequestId="123",
        severities="HIGH,BLOCKER",
        p=1,
        ps=50,
    )

    assert len(result.issues) == 1
    assert result.issues[0].key == "AY123"
    assert result.issues[0].severity == "HIGH"
    assert result.issues[0].issueStatus is None
    assert result.issues[0].resolution is None
    assert result.total == 1
    assert result.paging.total == 1


@pytest.mark.parametrize(
    ("arguments", "expected_filter"),
    [
        ({}, {"issueStatuses": "OPEN,CONFIRMED"}),
        (
            {"issueStatuses": "ACCEPTED, FALSE_POSITIVE"},
            {"issueStatuses": "ACCEPTED,FALSE_POSITIVE"},
        ),
        (
            {"issueStatuses": "OPEN,CONFIRMED,FALSE_POSITIVE,ACCEPTED,FIXED,DEFERRED"},
            {"issueStatuses": "OPEN,CONFIRMED,FALSE_POSITIVE,ACCEPTED,FIXED,DEFERRED"},
        ),
        # SonarQube Server's own status; the server decides whether it knows it.
        ({"issueStatuses": "IN_SANDBOX"}, {"issueStatuses": "IN_SANDBOX"}),
        # Some clients send null for filters they do not use.
        ({"issueStatuses": None}, {"issueStatuses": "OPEN,CONFIRMED"}),
        # The MCP SDK reads the string "null" as JSON null, as for the other filters.
        ({"issueStatuses": "null"}, {"issueStatuses": "OPEN,CONFIRMED"}),
        ({"issueStatuses": "ALL"}, {}),
    ],
)
@pytest.mark.asyncio
async def test_client_issue_search_sends_status_filter(
    mock_env, httpx_mock, arguments, expected_filter
):
    """A tool call sends exactly the requested status filter, unresolved by default."""
    from mcp_sonarcloud.server import mcp

    httpx_mock.add_response(json={"issues": [], "total": 0})

    async with Client(mcp) as client:
        result = await client.call_tool(
            "search_sonar_issues_in_projects", {"projects": ["project1"], **arguments}
        )

    assert not result.is_error
    request = httpx_mock.get_request()
    assert request.method == "GET"
    assert request.url.path == "/api/issues/search"
    assert sorted(request.url.params.multi_items()) == sorted(
        {
            "p": "1",
            "ps": "100",
            "projects": "project1",
            "organization": "test-org",
            **expected_filter,
        }.items()
    )


@pytest.mark.asyncio
async def test_client_issue_search_returns_resolution_and_issue_status(mock_env, httpx_mock):
    """Callers can tell open, accepted, and fixed issues apart."""
    from mcp_sonarcloud.server import mcp

    states = [
        ("OPEN", None, "OPEN"),
        ("RESOLVED", "WONTFIX", "ACCEPTED"),
        ("RESOLVED", "FALSE-POSITIVE", "FALSE_POSITIVE"),
        ("CLOSED", "REMOVED", "FIXED"),
        # "status" is deprecated, so a later API version may leave it out.
        (None, None, "OPEN"),
    ]
    issues = []
    for status, resolution, issue_status in states:
        issue = {
            "key": issue_status,
            "rule": "java:S1234",
            "component": "project1:src/Main.java",
            "message": "Test issue",
            "issueStatus": issue_status,
            "type": "BUG",
        }
        if status:
            issue["status"] = status
        # SonarCloud omits resolution on unresolved issues.
        if resolution:
            issue["resolution"] = resolution
        issues.append(issue)
    httpx_mock.add_response(json={"issues": issues, "total": len(issues)})

    async with Client(mcp) as client:
        result = await client.call_tool(
            "search_sonar_issues_in_projects",
            {"projects": ["project1"], "issueStatuses": "ALL"},
        )

    assert [
        (i["status"], i["resolution"], i["issueStatus"])
        for i in result.structured_content["issues"]
    ] == states


@pytest.mark.parametrize(
    "value", ["", " ", "OPEN,", "open", "RESOLVED", "OPEN,BOGUS", "ALL,OPEN"]
)
@pytest.mark.asyncio
async def test_client_issue_search_rejects_invalid_statuses(mock_env, httpx_mock, value):
    """A bad status filter is reported with the valid values and sends no request."""
    from mcp_sonarcloud.server import mcp

    async with Client(mcp) as client:
        result = await client.call_tool(
            "search_sonar_issues_in_projects", {"issueStatuses": value}
        )

    assert result.is_error
    assert result.content[0].text == (
        "Error executing tool search_sonar_issues_in_projects: "
        "issueStatuses must be a comma-separated list of: OPEN, CONFIRMED, "
        "FALSE_POSITIVE, ACCEPTED, FIXED, DEFERRED, IN_SANDBOX; or ALL on its own. "
        f"Got: {value!r}"
    )
    assert httpx_mock.get_requests() == []


@pytest.mark.asyncio
async def test_issue_status_default_is_in_the_tool_schema():
    """Clients can see the default filter and how to widen it."""
    from mcp_sonarcloud.server import mcp

    async with Client(mcp) as client:
        tools = (await client.list_tools()).tools

    tool = next(t for t in tools if t.name == "search_sonar_issues_in_projects")
    schema = tool.input_schema["properties"]["issueStatuses"]
    assert schema["default"] == "OPEN,CONFIRMED"
    assert "'ALL'" in schema["description"]
    # The tool description must not promise a filter that old servers ignore.
    assert "older than 10.4 ignores this filter" in tool.description


@pytest.mark.asyncio
async def test_get_project_quality_gate_status(mock_env, httpx_mock):
    """Test get_project_quality_gate_status tool."""
    from mcp_sonarcloud.server import get_project_quality_gate_status

    httpx_mock.add_response(
        url=(
            "https://sonarcloud.io/api/qualitygates/project_status"
            "?projectKey=test-project&pullRequest=123&organization=test-org"
        ),
        json={
            "projectStatus": {
                "status": "ERROR",
                "conditions": [
                    {
                        "status": "ERROR",
                        "metricKey": "new_coverage",
                        "actualValue": "65.5",
                        "errorThreshold": "80",
                    },
                    {
                        "status": "OK",
                        "metricKey": "new_bugs",
                        "actualValue": "0",
                        "errorThreshold": "0",
                    },
                ],
            }
        },
    )

    result = await get_project_quality_gate_status(
        projectKey="test-project", pullRequest="123"
    )

    assert result.status == "ERROR"
    assert len(result.conditions) == 2
    assert result.conditions[0].status == "ERROR"
    assert result.conditions[0].metricKey == "new_coverage"
    assert result.conditions[0].actualValue == "65.5"


@pytest.mark.asyncio
async def test_get_project_quality_gate_status_requires_identifier(mock_env):
    """The quality gate status endpoint needs an explicit project or analysis id."""
    from mcp_sonarcloud.server import get_project_quality_gate_status

    with pytest.raises(
        ToolError,
        match="At least one of analysisId, projectId, or projectKey must be provided",
    ):
        await get_project_quality_gate_status()


# Error handling tests: HTTP errors reach the caller as ToolError with the
# original httpx exception as the cause.


@pytest.mark.asyncio
async def test_make_request_401_unauthorized(mock_env, httpx_mock):
    """Test handling of 401 Unauthorized error."""
    import httpx

    from mcp_sonarcloud.server import search_my_sonarqube_projects

    httpx_mock.add_response(
        url="https://sonarcloud.io/api/components/search?p=1&organization=test-org",
        status_code=401,
        json={"errors": [{"msg": "Unauthorized"}]},
    )

    with pytest.raises(ToolError) as exc_info:
        await search_my_sonarqube_projects(page="1")

    cause = exc_info.value.__cause__
    assert isinstance(cause, httpx.HTTPStatusError)
    assert cause.response.status_code == 401
    assert str(exc_info.value) == "SonarCloud returned HTTP 401 Unauthorized: Unauthorized"


@pytest.mark.asyncio
async def test_make_request_404_not_found(mock_env, httpx_mock):
    """Test handling of 404 Not Found error."""
    import httpx

    from mcp_sonarcloud.server import show_hotspot

    httpx_mock.add_response(
        url="https://sonarcloud.io/api/hotspots/show?hotspot=INVALID&organization=test-org",
        status_code=404,
        json={"errors": [{"msg": "Hotspot not found"}]},
    )

    with pytest.raises(ToolError) as exc_info:
        await show_hotspot(hotspot="INVALID")

    cause = exc_info.value.__cause__
    assert isinstance(cause, httpx.HTTPStatusError)
    assert cause.response.status_code == 404
    assert str(exc_info.value) == "SonarCloud returned HTTP 404 Not Found: Hotspot not found"


@pytest.mark.asyncio
async def test_make_request_500_server_error(mock_env, httpx_mock):
    """Test handling of 500 Internal Server Error."""
    import httpx

    from mcp_sonarcloud.server import list_quality_gates

    httpx_mock.add_response(
        url="https://sonarcloud.io/api/qualitygates/list?organization=test-org",
        status_code=500,
        json={"errors": [{"msg": "Internal server error"}]},
    )

    with pytest.raises(ToolError) as exc_info:
        await list_quality_gates()

    cause = exc_info.value.__cause__
    assert isinstance(cause, httpx.HTTPStatusError)
    assert cause.response.status_code == 500
    assert str(exc_info.value) == "SonarCloud returned HTTP 500 Internal Server Error: Internal server error"


@pytest.mark.asyncio
async def test_make_request_403_forbidden(mock_env, httpx_mock):
    """Test handling of 403 Forbidden error."""
    import httpx

    from mcp_sonarcloud.server import get_quality_gate_by_project

    httpx_mock.add_response(
        url="https://sonarcloud.io/api/qualitygates/get_by_project?project=private-project&organization=test-org",
        status_code=403,
        json={"errors": [{"msg": "Insufficient privileges"}]},
    )

    with pytest.raises(ToolError) as exc_info:
        await get_quality_gate_by_project(project="private-project")

    cause = exc_info.value.__cause__
    assert isinstance(cause, httpx.HTTPStatusError)
    assert cause.response.status_code == 403
    assert str(exc_info.value) == "SonarCloud returned HTTP 403 Forbidden: Insufficient privileges"


# Edge case tests


@pytest.mark.asyncio
async def test_search_projects_empty_results(mock_env, httpx_mock):
    """Test search_my_sonarqube_projects with no results."""
    from mcp_sonarcloud.server import search_my_sonarqube_projects

    httpx_mock.add_response(
        url="https://sonarcloud.io/api/components/search?p=1&organization=test-org",
        json={
            "components": [],
            "paging": {"pageIndex": 1, "pageSize": 100, "total": 0},
        },
    )

    result = await search_my_sonarqube_projects(page="1")

    assert len(result.projects) == 0
    assert result.paging.total == 0


@pytest.mark.asyncio
async def test_search_projects_without_organization_uses_track_qualifier(
    httpx_mock, isolate_runtime_dirs
):
    """Without an organization, the project search should fall back to TRK filtering."""
    from mcp_sonarcloud.server import search_my_sonarqube_projects

    with patch.dict(
        os.environ,
        {
            "SONARCLOUD_TOKEN": "test-token",
            "MCP_SONARCLOUD_CONFIG_DIR": str(isolate_runtime_dirs["config_dir"]),
            "MCP_SONARCLOUD_STATE_DIR": str(isolate_runtime_dirs["state_dir"]),
            "MCP_SONARCLOUD_CACHE_DIR": str(isolate_runtime_dirs["cache_dir"]),
        },
        clear=True,
    ):
        httpx_mock.add_response(
            url="https://sonarcloud.io/api/components/search?p=1&qualifiers=TRK",
            json={
                "components": [{"key": "project-1", "name": "Project 1"}],
                "paging": {"pageIndex": 1, "pageSize": 100, "total": 1},
            },
        )

        result = await search_my_sonarqube_projects(page="1")

    assert len(result.projects) == 1
    assert result.projects[0].key == "project-1"


@pytest.mark.asyncio
async def test_search_hotspots_with_optional_fields_missing(mock_env, httpx_mock):
    """Test search_hotspots when optional fields are null."""
    from mcp_sonarcloud.server import search_hotspots

    httpx_mock.add_response(
        url="https://sonarcloud.io/api/hotspots/search?projectKey=test-project&p=1&ps=100&organization=test-org",
        json={
            "hotspots": [
                {
                    "key": "AX123",
                    "component": "test.java",
                    "message": "Test hotspot",
                    "status": "TO_REVIEW",
                    # Optional fields missing: author, resolution, line, vulnerabilityProbability
                },
            ],
            "paging": {"pageIndex": 1, "pageSize": 100, "total": 1},
        },
    )

    result = await search_hotspots(projectKey="test-project")

    assert len(result["hotspots"]) == 1
    assert result["hotspots"][0]["author"] is None
    assert result["hotspots"][0]["resolution"] is None
    assert result["hotspots"][0]["line"] is None


@pytest.mark.asyncio
async def test_change_hotspot_status_empty_response(mock_env, httpx_mock):
    """Test change_hotspot_status with empty response body."""
    from mcp_sonarcloud.server import change_hotspot_status

    # Empty response is common for successful POST operations
    httpx_mock.add_response(
        url="https://sonarcloud.io/api/hotspots/change_status?organization=test-org",
        method="POST",
        content=b"",  # Explicitly empty response
    )

    result = await change_hotspot_status(hotspot="AX123", status="TO_REVIEW")

    assert result["success"] is True
    assert "AX123" in result["message"]


@pytest.mark.asyncio
async def test_get_project_quality_gate_status_no_conditions(mock_env, httpx_mock):
    """Test quality gate status with no conditions (edge case)."""
    from mcp_sonarcloud.server import get_project_quality_gate_status

    httpx_mock.add_response(
        url="https://sonarcloud.io/api/qualitygates/project_status?projectKey=test-project&organization=test-org",
        json={
            "projectStatus": {
                "status": "NONE",
                "conditions": [],
            }
        },
    )

    result = await get_project_quality_gate_status(projectKey="test-project")

    assert result.status == "NONE"
    assert len(result.conditions) == 0


# Organization requirement tests


def test_require_organization_missing(isolate_runtime_dirs):
    """Test require_organization fails when SONARCLOUD_ORGANIZATION is not set."""
    from mcp_sonarcloud.server import require_organization

    with (
        patch.dict(
            os.environ,
            {
                "SONARCLOUD_TOKEN": "test-token",
                "MCP_SONARCLOUD_CONFIG_DIR": str(isolate_runtime_dirs["config_dir"]),
                "MCP_SONARCLOUD_STATE_DIR": str(isolate_runtime_dirs["state_dir"]),
                "MCP_SONARCLOUD_CACHE_DIR": str(isolate_runtime_dirs["cache_dir"]),
            },
            clear=True,
        ),
        pytest.raises(
            ValueError,
            match="requires SONARCLOUD_ORGANIZATION to be set via the environment or config.toml",
        ),
    ):
        require_organization("test_action")


def test_require_organization_present(mock_env):
    """Test require_organization succeeds when SONARCLOUD_ORGANIZATION is set."""
    from mcp_sonarcloud.server import require_organization

    config = require_organization("test_action")

    assert config["organization"] == "test-org"
    assert config["token"] == "test-token"


@pytest.mark.asyncio
async def test_list_issue_authors_without_organization(httpx_mock, isolate_runtime_dirs):
    """Test list_issue_authors fails without organization set."""
    from mcp_sonarcloud.server import list_issue_authors

    with patch.dict(
        os.environ,
        {
            "SONARCLOUD_TOKEN": "test-token",
            "MCP_SONARCLOUD_CONFIG_DIR": str(isolate_runtime_dirs["config_dir"]),
            "MCP_SONARCLOUD_STATE_DIR": str(isolate_runtime_dirs["state_dir"]),
            "MCP_SONARCLOUD_CACHE_DIR": str(isolate_runtime_dirs["cache_dir"]),
        },
        clear=True,
    ), pytest.raises(
        ToolError, match="list_issue_authors requires SONARCLOUD_ORGANIZATION"
    ):
        await list_issue_authors()


# Additional parameter combination tests


@pytest.mark.asyncio
async def test_show_component_with_branch(mock_env, httpx_mock):
    """Test show_component with branch parameter."""
    from mcp_sonarcloud.server import show_component

    httpx_mock.add_response(
        url="https://sonarcloud.io/api/components/show?component=project1&branch=develop&organization=test-org",
        json={"component": {"key": "project1", "name": "Project 1", "branch": "develop"}},
    )

    result = await show_component(component="project1", branch="develop")

    assert result["component"]["key"] == "project1"
    assert result["component"]["branch"] == "develop"


@pytest.mark.asyncio
async def test_show_component_with_pull_request(mock_env, httpx_mock):
    """Test show_component with pullRequest parameter."""
    from mcp_sonarcloud.server import show_component

    httpx_mock.add_response(
        url="https://sonarcloud.io/api/components/show?component=project1&pullRequest=456&organization=test-org",
        json={"component": {"key": "project1", "name": "Project 1", "pullRequest": "456"}},
    )

    result = await show_component(component="project1", pullRequest="456")

    assert result["component"]["key"] == "project1"
    assert result["component"]["pullRequest"] == "456"


@pytest.mark.asyncio
async def test_search_hotspots_with_multiple_files(mock_env, httpx_mock):
    """Test search_hotspots with multiple files filter."""
    from mcp_sonarcloud.server import search_hotspots

    httpx_mock.add_response(
        url=(
            "https://sonarcloud.io/api/hotspots/search?projectKey=test-project&p=1&ps=100"
            "&files=src/main.java,src/util.java&branch=main&organization=test-org"
        ),
        json={
            "hotspots": [],
            "paging": {"pageIndex": 1, "pageSize": 100, "total": 0},
        },
    )

    result = await search_hotspots(
        projectKey="test-project",
        files="src/main.java,src/util.java",
        branch="main",
    )

    assert result["paging"]["total"] == 0


@pytest.mark.asyncio
async def test_get_project_quality_gate_status_by_analysis_id(mock_env, httpx_mock):
    """Test get_project_quality_gate_status using analysisId."""
    from mcp_sonarcloud.server import get_project_quality_gate_status

    httpx_mock.add_response(
        url="https://sonarcloud.io/api/qualitygates/project_status?analysisId=AX999&organization=test-org",
        json={
            "projectStatus": {
                "status": "OK",
                "conditions": [],
            }
        },
    )

    result = await get_project_quality_gate_status(analysisId="AX999")

    assert result.status == "OK"
