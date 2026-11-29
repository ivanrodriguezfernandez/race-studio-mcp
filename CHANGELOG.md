# Changelog

## 0.2.0 (2026-11-29)

First release for end users on Windows.

- **Claude Desktop extension** (`.mcpb`): one-click install; Claude Desktop installs Python and the
  dependencies. Optional setting to add folders with exported `.zconf2` files.
- **Finds Race Studio 3's configurations automatically on Windows** (its install folder is read from the
  registry; `C:\AIM_SPORT\RaceStudio3` by default) and marks the ones in its Trash.
- `rs3mcp [FOLDER ...]`: extra folders to search; `RS3_CONFIG_DIR` now uses the OS path separator (`;` on
  Windows); `rs3mcp --version`.
- **Output checked against Race Studio 3.85.18**, tab by tab, and fixed where it differed:
  - channels: display unit, sampling frequency, custom dash label;
  - multistate icon channels: the first matching state wins (it was documented the other way round);
  - math channels: where Race Studio 3 shows each kind, and a warning for polynomial formulas that Race
    Studio 3's editor would replace;
  - alarms grouped per condition with all their outputs and LED blink modes;
  - CAN output: bytes, byte order and transmit rate;
  - display pages in order, with channel and label per widget; lap detection parameters translated;
  - configurations exported by Race Studio 3.85 (or its own folder) list only some ECU/CAN stream channels:
    the ones referenced elsewhere are shown and a warning explains why.

## 0.1.0 (2026-11-27)

- Read-only MCP server for `.zconf2` files and Race Studio 3 configuration folders: channels, math channels,
  alarms, shift lights, CAN output, display pages, parameters, preview image, comparison of two
  configurations and free exploration of the files.
