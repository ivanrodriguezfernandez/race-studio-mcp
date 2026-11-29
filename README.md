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

## Install

In PowerShell:

```powershell
# uv installs Python and the server for you (https://docs.astral.sh/uv/)
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

# open a new PowerShell window, then:
uv tool install https://github.com/ivanrodriguezfernandez/race-studio-mcp/archive/refs/heads/main.zip
```

This installs `rs3mcp.exe` in `%USERPROFILE%\.local\bin`.

On **Windows on ARM** (Snapdragon laptops) add `--python cpython-3.13-windows-x86_64-none` to the
`uv tool install` command: one of the dependencies has no ARM64 build, and Windows runs x64 Python fine.

To update, run the same `uv tool install` command with `--reinstall --refresh`.

### Connect it to Claude Desktop

In Claude Desktop open *Settings → Developer → Edit Config* (`%APPDATA%\Claude\claude_desktop_config.json`),
add the server and restart Claude Desktop:

```json
{
  "mcpServers": {
    "race-studio-3": {
      "command": "C:\\Users\\YOUR_USER\\.local\\bin\\rs3mcp.exe"
    }
  }
}
```

### Connect it to Claude Code

```powershell
claude mcp add race-studio-3 -- "$env:USERPROFILE\.local\bin\rs3mcp.exe"
```

## Where it finds configurations

- **Race Studio 3's own configurations**, found automatically: everything in its *All Configurations* list
  (`C:\AIM_SPORT\RaceStudio3\user\cfgs` in a default install). Configurations in Race Studio 3's Trash are
  marked as such.
- **Exported `.zconf2` files** in the folders listed in the `RS3_CONFIG_DIR` environment variable (several
  separated by `;`). Setting it replaces the automatic search, so include Race Studio 3's folder if you want both:

  ```json
  "race-studio-3": {
    "command": "C:\\Users\\YOUR_USER\\.local\\bin\\rs3mcp.exe",
    "env": { "RS3_CONFIG_DIR": "C:\\Users\\YOUR_USER\\Documents\\AiM;C:\\AIM_SPORT\\RaceStudio3\\user\\cfgs" }
  }
  ```

- Or just give Claude the full path of a `.zconf2` file.

## Tools

| Tool | What it does |
|---|---|
| `list_configs` | Configurations found (Race Studio 3 and `RS3_CONFIG_DIR`) |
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

## Status

- [x] Read-only MCP server
- [x] Output checked against Race Studio 3
- [x] Windows install tested (in the validation VM)
- [ ] Editing configurations
- [ ] Session data (`.xrk`)
