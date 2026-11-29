# race-studio-mcp

An [MCP](https://modelcontextprotocol.io) server that lets Claude (or any MCP client) read and analyze
AiM dash and logger configurations: `.zconf2` files exported from Race Studio 3, or the `user/cfgs/cfg_*`
folders of an RS3 installation.

Race Studio 3 has no API, so the server works directly on the configuration files. Format details are in
[docs/zconf2-format.md](docs/zconf2-format.md).

> Not affiliated with AiM Tech. Race Studio 3 is a trademark of its owner.

## Tools

| Tool | What it does |
|---|---|
| `list_configs` | Configurations available in `RS3_CONFIG_DIR` |
| `get_summary` | Name, notes, device, history, channels per source |
| `get_channels` | Channels (filter by source and name), with CAN ids |
| `get_math_channels` | Math channels as readable text (conditions and formulas) |
| `get_alarms` | LEDs, messages, popups and colors, with their trigger condition |
| `get_shift_lights` | rpm and color of each shift light LED |
| `get_can_output` | Frames transmitted by the dash and their signals |
| `get_pages` | Display pages and widgets |
| `get_parameters` | General parameters |
| `get_preview` | Image of the main display page |
| `compare_configs` | Differences between two configurations |
| `search`, `list_files`, `get_raw_xml` | Free exploration of the XML files |
| `check_cff` | Integrity of the files compiled for the dash |

## Setup

```bash
uv sync
uv run pytest
```

Put your configurations in `samples/` (ignored by git) or point `RS3_CONFIG_DIR` at other folders
(several paths separated by `:`).

### Claude Code

```bash
claude mcp add race-studio-3 --scope project \
  -e RS3_CONFIG_DIR="$PWD/samples" -- "$PWD/.venv/bin/rs3mcp"
```

This writes a `.mcp.json` in the project; Claude Code picks the server up when opened in this folder.

## Status

- [x] Phase 0: format analyzed
- [x] Phase 1: read-only MCP
- [x] Phase 2: reproducible Windows 11 ARM VM with Race Studio 3 (see [vm/](vm/README.md))
- [x] Phase 2b: import a `.zconf2` in Race Studio 3 and check it matches what the MCP reports (see `docs/zconf2-format.md`, "verified in RS3")
- [ ] Phase 3: editing configurations
- [ ] Phase 4: session data (`.xrk`)
