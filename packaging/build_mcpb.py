#!/usr/bin/env python3
"""Builds the Claude Desktop extension (dist/race-studio-mcp-<version>.mcpb).

The bundle uses the MCPB "uv" runtime: it carries the source, pyproject.toml and uv.lock, and
Claude Desktop installs Python and the dependencies itself. Requires Node.js (for npx).

    python3 packaging/build_mcpb.py
"""

import json
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

MCPB_CLI = "@anthropic-ai/mcpb@2.1.2"
ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    manifest = json.loads((ROOT / "packaging/mcpb/manifest.json").read_text())
    if manifest["version"] != version:
        sys.exit(f"packaging/mcpb/manifest.json has version {manifest['version']}, pyproject.toml {version}")

    stage = ROOT / "dist/mcpb"
    shutil.rmtree(stage, ignore_errors=True)
    (stage / "src/rs3mcp").mkdir(parents=True)
    for name in ("manifest.json", "icon.png"):
        shutil.copy(ROOT / "packaging/mcpb" / name, stage / name)
    for name in ("pyproject.toml", "uv.lock", "README.md"):
        shutil.copy(ROOT / name, stage / name)
    for source in (ROOT / "src/rs3mcp").glob("*.py"):
        shutil.copy(source, stage / "src/rs3mcp" / source.name)

    out = ROOT / f"dist/race-studio-mcp-{version}.mcpb"
    npx = shutil.which("npx") or sys.exit("npx not found: install Node.js")
    subprocess.run([npx, "-y", MCPB_CLI, "validate", str(stage / "manifest.json")], check=True)
    subprocess.run([npx, "-y", MCPB_CLI, "pack", str(stage), str(out)], check=True)
    print(out)


if __name__ == "__main__":
    main()
