# race-studio-mcp

An [MCP](https://modelcontextprotocol.io) server that lets Claude (or any MCP client) read and analyze
AiM dash and logger configurations: `.zconf2` files exported from Race Studio 3, or the `user/cfgs/cfg_*`
folders of an RS3 installation. Its output has been checked tab by tab against Race Studio 3 itself, running
in a reproducible Windows 11 ARM virtual machine on a Mac ([vm/](vm/README.md)).

![Race Studio 3.85.18 running in the Windows 11 ARM VM](docs/images/rs3-main.png)

Race Studio 3 has no API, so the server works directly on the configuration files. Format details are in
[docs/zconf2-format.md](docs/zconf2-format.md).

> Not affiliated with AiM Tech. Race Studio 3 is a trademark of its owner; screenshots are for documentation.

## Tools

| Tool | What it does |
|---|---|
| `list_configs` | Configurations available in `RS3_CONFIG_DIR` |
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
| `search`, `list_files`, `get_raw_xml` | Free exploration of the XML files |
| `check_cff` | Integrity of the files compiled for the dash |

## Checked against Race Studio 3

A real configuration (an MXS 1.2 Strada with a Hondata ECU) was imported into Race Studio 3.85.18 and every
tab was compared with the MCP output. What differed was fixed and is covered by the tests.

| Race Studio 3 tab | MCP |
|---|---|
| Channels, ECU Stream, CAN2 Stream | `get_channels` |
| Math Channels | `get_math_channels`, type `formula` |
| Shift Lights and Alarms | `get_shift_lights`, `get_alarms`, `get_math_channels` type `condition` |
| Icons Manager | `get_math_channels`, type `multistate` |
| CAN Output | `get_can_output` |
| Display | `get_pages` |
| Parameters | `get_parameters` |

![Shift Lights and Alarms tab](docs/images/rs3-shift-lights.png)

![Parameters tab](docs/images/rs3-parameters.png)

Worth knowing:

- **Race Studio 3's math channel editor only understands `channel × a + b`.** Polynomial formulas (sensor
  curves) are shown there as a linear correction with just the first two coefficients, while the dash computes
  the full polynomial; saving one from the editor would replace it. `get_math_channels` adds a `warning` to them.
- **Exports from Race Studio 3.85 leave the ECU and CAN stream channels out of the channel list** (they only
  live in encrypted files). `get_channels` still lists the ones referenced by alarms, displays or CAN output
  (`listed: false`) and `get_summary` warns.
- The ECU protocol name (e.g. "HONDATA - KPRO4_CAN") is only stored in encrypted files.
- Condition thresholds are in the channel's internal units: battery conditions compare millivolts, while
  Race Studio 3 shows volts.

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

## Race Studio 3 VM

[vm/](vm/README.md) builds a Windows 11 ARM64 VM with Race Studio 3 on Apple Silicon, fully unattended and
reproducible (Packer + Vagrant + UTM): `cd vm && make up`. [vm/tools/](vm/tools/README.md) drives Race Studio
3's UI from the Mac (screenshots, clicks, text), which is how the checks above were done.

## Status

- [x] Phase 0: format analyzed
- [x] Phase 1: read-only MCP
- [x] Phase 2: reproducible Windows 11 ARM VM with Race Studio 3
- [x] Phase 2b: MCP output checked against Race Studio 3
- [ ] Phase 3: editing configurations
- [ ] Phase 4: session data (`.xrk`)
