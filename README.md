# race-studio-mcp

Ask Claude about your AiM dash and logger configurations. This [MCP](https://modelcontextprotocol.io) server
lets Claude (Claude Desktop or Claude Code) read the configurations of your Race Studio 3 installation on
Windows, or `.zconf2` files you export, and answer questions about them.

![Race Studio 3](docs/images/rs3-main.png)

> Not affiliated with AiM Tech. Race Studio 3 is a trademark of its owner; screenshots are for documentation.

For example:

- *Which alarms does my MXS have, and what triggers each one?*
- *Explain the CAN frames the dash sends: bytes, byte order and rate.*
- *At what rpm does each shift light come on?*
- *What changed between V2-6 and V3-7?*
- *Which channels does the main display page show?*

It reads configurations only; it does not change them or talk to the device.

## Requirements

- Windows 10 or 11 with [Race Studio 3](https://www.aim-sportline.com/docs/racestudio3/html/release/download-release.html)
- [Claude Desktop](https://claude.ai/download) or [Claude Code](https://claude.com/claude-code)

## Install in Claude Desktop (recommended)

The server is packaged as a Claude Desktop extension (`.mcpb` file): no Python, terminal or config files
needed.

1. **Download** `race-studio-mcp-<version>.mcpb` from the
   [latest release](https://github.com/ivanrodriguezfernandez/race-studio-mcp/releases/latest).
2. **Open it with Claude Desktop**, either way:
   - double-click the file, or drag it into the Claude Desktop window;
   - or in Claude Desktop go to *Settings → Extensions → Advanced settings → Install Extension…* and pick the
     file (in newer versions: *Settings → Desktop app → Extensions → Manage*).
3. **Review and click *Install***. The *Folders with exported configurations* setting is optional: Race
   Studio 3's own configurations are found automatically; add folders only if you keep `.zconf2` files
   elsewhere. You can change it later in the extension's settings.
4. **Wait for the first start**: the first time, Claude Desktop downloads Python and the dependencies (about a
   minute; needs internet). Later starts are immediate.
5. **Check it works**: start a new chat and ask *"List my Race Studio 3 configurations"*.

To **update**, install the `.mcpb` of a newer release the same way. To **uninstall**, remove it from
*Settings → Extensions*.

If it does not work:

- Update Claude Desktop and restart it.
- If the install window closes without installing anything, that is a known issue of some Windows builds of
  Claude Desktop ([mcpb#281](https://github.com/modelcontextprotocol/mcpb/issues/281)). The reporter got it
  working by extracting the `.mcpb` (it is a zip file) and installing the folder as an unpacked extension,
  from the same *Advanced settings* section. Or use the manual install below.
- Official help: [Getting started with local MCP servers on Claude Desktop](https://support.claude.com/en/articles/10949351-getting-started-with-local-mcp-servers-on-claude-desktop).

## Install manually (Claude Code, or without the extension)

In PowerShell:

```powershell
# uv installs Python and the server (https://docs.astral.sh/uv/)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

# open a new PowerShell window, then (pick the version from the releases page):
uv tool install https://github.com/ivanrodriguezfernandez/race-studio-mcp/archive/refs/tags/v0.2.0.zip
```

This installs `rs3mcp.exe` in `%USERPROFILE%\.local\bin`. To update, run the same command with the newer
version and `--reinstall`.

Claude Code:

```powershell
claude mcp add race-studio-3 -- "$env:USERPROFILE\.local\bin\rs3mcp.exe"
```

Claude Desktop without the extension: *Settings → Developer → Edit Config*
(`%APPDATA%\Claude\claude_desktop_config.json`), then restart Claude Desktop:

```json
{
  "mcpServers": {
    "race-studio-3": {
      "command": "C:\\Users\\YOUR_USER\\.local\\bin\\rs3mcp.exe",
      "args": ["C:\\Users\\YOUR_USER\\Documents\\AiM"]
    }
  }
}
```

`args` is optional: folders with exported `.zconf2` files, searched in addition to Race Studio 3's own.

## Where it finds configurations

- **Race Studio 3's own configurations**, found automatically: everything in its *All Configurations* list
  (`C:\AIM_SPORT\RaceStudio3\user\cfgs` in a default install). Configurations in Race Studio 3's Trash are
  marked as such.
- **Folders you choose** with exported `.zconf2` files: in the extension settings, or as arguments of
  `rs3mcp.exe` (see above). The `RS3_CONFIG_DIR` environment variable (folders separated by `;`) replaces
  the automatic search instead.
- Or just give Claude the full path of a `.zconf2` file.

## Tools

| Tool | What it does |
|---|---|
| `list_configs` | Configurations found (Race Studio 3 and the chosen folders) |
| `get_summary` | Name, notes, device, version history, channels per source, warnings |
| `get_channels` | Channels with display unit, sampling frequency, enabled flag, custom dash label and CAN ids |
| `get_math_channels` | Computed channels as readable text: formulas, alarm conditions and multistate icon states |
| `get_alarms` | Alarms as Race Studio 3 lists them: condition, priority and outputs (LED and blink mode, message, popup, value color) |
| `get_shift_lights` | rpm and color of each shift light LED |
| `get_can_output` | Frames transmitted by the dash: rate, and the bytes and byte order of each signal |
| `get_pages` | Display pages in order, with the channel and label of each widget |
| `get_parameters` | Lap detection settings (method, GPS track width, lap time hold) |
| `get_preview` | Image of the main display page |
| `compare_configs` | Differences between two configurations |
| `search`, `list_files`, `get_raw_xml` | Free exploration of the configuration files |
| `check_cff` | Integrity of the files compiled for the dash |

## Checked against Race Studio 3

A real configuration (an MXS 1.2 Strada with a Hondata ECU) was imported into Race Studio 3.85.18 and every
tab was compared with what the server reports. Differences were fixed and are covered by tests.

| Race Studio 3 tab | Tool |
|---|---|
| Channels, ECU Stream, CAN2 Stream | `get_channels` |
| Math Channels | `get_math_channels` (type `formula`) |
| Shift Lights and Alarms | `get_shift_lights`, `get_alarms`, `get_math_channels` (type `condition`) |
| Icons Manager | `get_math_channels` (type `multistate`) |
| CAN Output | `get_can_output` |
| Display | `get_pages` |
| Parameters | `get_parameters` |

![Shift Lights and Alarms tab](docs/images/rs3-shift-lights.png)

![Parameters tab](docs/images/rs3-parameters.png)

Worth knowing:

- **Race Studio 3's math channel editor only understands `channel × a + b`.** Polynomial formulas (sensor
  curves) appear there as a linear correction with only the first two coefficients, while the dash computes
  the full polynomial; saving one from that editor would replace it. The server flags them with a `warning`.
- **Race Studio 3 (3.85) keeps the ECU and CAN stream channels in encrypted files**, both in its own folder
  and in its exports. The server lists the ones that alarms, displays or CAN output use (`listed: false`) and
  `get_summary` warns. The configuration used for the checks, exported with Race Studio 3.83, lists them all.
- The ECU protocol name (e.g. "HONDATA - KPRO4_CAN") is only stored in encrypted files.
- Condition thresholds are in the channel's internal units: battery conditions compare millivolts, while
  Race Studio 3 shows volts.

## Development

```bash
uv sync
uv run pytest      # most tests need a sample configuration in samples/ (not published)
```

- [docs/zconf2-format.md](docs/zconf2-format.md): the configuration format, with what was verified in Race
  Studio 3.
- [vm/](vm/README.md): the validation environment used to develop this on a Mac, without a Windows PC. It
  builds a Windows 11 ARM virtual machine with Race Studio 3, fully unattended and reproducible (Packer +
  Vagrant + UTM), and [vm/tools/](vm/tools/README.md) drives Race Studio 3's UI from the Mac. That is how the
  checks above were done and how the Windows install steps above were tested. End users don't need it.

To run the server from a checkout (any OS): `claude mcp add race-studio-3 -- uv run --directory <checkout> rs3mcp`.

### Releasing

1. Bump `version` in `pyproject.toml` and `packaging/mcpb/manifest.json` (a test checks they match), run
   `uv sync` and add the changes to [CHANGELOG.md](CHANGELOG.md).
2. `python3 packaging/build_mcpb.py` builds `dist/race-studio-mcp-<version>.mcpb` (needs Node.js for the
   official `mcpb` packer). The extension uses the MCPB `uv` runtime: it ships the source and `uv.lock`, and
   Claude Desktop installs Python and the locked dependencies.
3. Commit, tag `v<version>`, push, and create the GitHub release with the `.mcpb` attached:
   `gh release create v<version> dist/race-studio-mcp-<version>.mcpb --notes-file <notes>`.

## Status

- [x] Read-only MCP server
- [x] Output checked against Race Studio 3
- [x] Windows install and Claude Desktop extension tested (in the validation VM)
- [ ] Editing configurations
- [ ] Session data (`.xrk`)
