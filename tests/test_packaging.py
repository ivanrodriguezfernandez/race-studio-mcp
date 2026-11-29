"""The Claude Desktop extension manifest must stay in sync with the package."""

import asyncio
import json
import tomllib
from pathlib import Path

from rs3mcp import __version__, server

ROOT = Path(__file__).parent.parent
MANIFEST = json.loads((ROOT / "packaging/mcpb/manifest.json").read_text(encoding="utf-8"))


def test_versions_match():
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert MANIFEST["version"] == pyproject["project"]["version"] == __version__


def test_manifest_lists_every_tool():
    tools = {t.name for t in asyncio.run(server.mcp.list_tools())}
    assert {t["name"] for t in MANIFEST["tools"]} == tools


def test_folder_arguments(monkeypatch, tmp_path):
    monkeypatch.setenv("RS3_CONFIG_DIR", str(tmp_path / "missing"))
    monkeypatch.setattr(server, "_extra_dirs", [])
    monkeypatch.setattr("sys.argv", ["rs3mcp", str(tmp_path), "${user_config.config_folders}", ""])
    monkeypatch.setattr(server.mcp, "run", lambda: None)
    server.main()
    assert server._dirs() == [tmp_path, tmp_path / "missing"]
