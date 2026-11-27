"""MCP server for AiM Race Studio 3 configurations.

Environment variables:
    RS3_CONFIG_DIR  folders to search for configurations (.zconf2 files or cfg_* folders),
                    separated by ':'. Default: ./samples
"""

from __future__ import annotations

import os
import zipfile
from pathlib import Path

from mcp.server.mcpserver import Image, MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from .config import Config, diff

mcp = MCPServer(
    "race-studio-3",
    instructions=(
        "Tools for reading AiM dash/logger configurations (Race Studio 3). "
        "Start with list_configs and get_summary. The `config` parameter accepts a path to a "
        ".zconf2, an RS3 cfg_* folder, or just the file name if it is in RS3_CONFIG_DIR. "
        "Thresholds are shown in the channel's internal units (e.g. Ext_Battery in mV). "
        "ECU channels (CAN1/CAN2 Stream) come from an encrypted protocol: their names and CAN "
        "IDs are known, but not the full protocol."
    ),
)


def _dirs() -> list[Path]:
    raw = os.environ.get("RS3_CONFIG_DIR") or str(Path.cwd() / "samples")
    return [Path(d).expanduser() for d in raw.split(":") if d]


_cache: dict[tuple[str, float], Config] = {}


def _resolve(config: str | None) -> Path:
    if config:
        p = Path(config).expanduser()
        if p.exists():
            return p
        for d in _dirs():
            if (d / config).exists():
                return d / config
        raise ToolError(f"Configuration '{config}' not found. Use list_configs.")
    found = _find_configs()
    if len(found) == 1:
        return found[0]
    raise ToolError(f"Specify `config`: {len(found)} configurations available (list_configs).")


def _load(config: str | None) -> Config:
    p = _resolve(config)
    key = (str(p.resolve()), p.stat().st_mtime)
    if key not in _cache:
        try:
            _cache[key] = Config.open(p)
        except (zipfile.BadZipFile, FileNotFoundError, StopIteration) as e:
            raise ToolError(f"'{p}' does not look like a Race Studio 3 configuration: {e!r}") from e
    return _cache[key]


def _find_configs() -> list[Path]:
    out: list[Path] = []
    for d in _dirs():
        if not d.is_dir():
            continue
        out += sorted(d.rglob("*.zconf2"))
        out += sorted(a.parent for a in d.rglob("*.aimcfg") if "cfg_" in a.parent.name)
    return out


@mcp.tool()
def list_configs() -> list[dict]:
    """List available Race Studio 3 configurations (.zconf2 files and cfg_* folders)."""
    out = []
    for p in _find_configs():
        try:
            c = _load(str(p))
            out.append({"config": str(p), "name": c.cfg.get("Name"), "device": c.device.get("Type"),
                        "last_modified": c.cfg.get("LastModDate")})
        except Exception as e:  # noqa: BLE001 - one broken config must not hide the others
            out.append({"config": str(p), "error": str(e)})
    return out


@mcp.tool()
def get_summary(config: str | None = None) -> dict:
    """Configuration summary: name, notes, device, version history, channel count per source
    and enabled features."""
    return _load(config).summary()


@mcp.tool()
def get_channels(config: str | None = None, source: str | None = None, query: str | None = None) -> list[dict]:
    """Configuration channels. `source` filters by origin: 'Channels' (the logger's own inputs:
    GPS, analog, battery), 'CAN1 Stream' (ECU), 'CAN2 Stream' (sensors on the second CAN bus),
    'MathChannels'. `query` filters by name."""
    chs = _load(config).channels(source)
    if query:
        q = query.lower()
        chs = [c for c in chs if q in c["name"].lower() or q in c["short_name"].lower()]
    return chs


@mcp.tool()
def get_math_channels(config: str | None = None, name: str | None = None) -> list[dict]:
    """Math channels (computed channels) with a human-readable definition: conditions
    (1 when...), multistate (value depending on conditions) or formulas."""
    ms = _load(config).math_channels()
    if name:
        ms = [m for m in ms if name.lower() in m["name"].lower()]
    return ms


@mcp.tool()
def get_alarms(config: str | None = None) -> list[dict]:
    """All alarms: LEDs, text messages, popups and on-screen value color changes, with the
    math channel that triggers each one and its condition."""
    return _load(config).alarms()


@mcp.tool()
def get_shift_lights(config: str | None = None) -> dict:
    """Shift lights: the rpm at which each LED turns on, colors, and the all-blink rpm."""
    return _load(config).shift_lights()


@mcp.tool()
def get_can_output(config: str | None = None) -> list[dict]:
    """Frames the dash transmits on CAN (CAN Output): bitrate, 120 ohm termination, and for
    each ID its signals with start bit and length."""
    return _load(config).can_outputs()


@mcp.tool()
def get_pages(config: str | None = None) -> list[dict]:
    """Dash display pages and their widgets (channel shown, position, texts, icons)."""
    return _load(config).pages()


@mcp.tool()
def get_parameters(config: str | None = None) -> dict:
    """General parameters (GPS lap detection, lap time display duration...)."""
    return _load(config).parameters()


@mcp.tool()
def get_preview(config: str | None = None) -> Image:
    """Preview image of the dash's main page, rendered by RS3."""
    png = _load(config).preview_png()
    if png is None:
        raise ToolError("The configuration has no preview image")
    return Image(data=png, format="png")


@mcp.tool()
def compare_configs(config_a: str, config_b: str) -> dict:
    """Differences between two configurations (channels, math channels, alarms, shift lights,
    CAN output, parameters): what was added, removed or changed from A to B."""
    return diff(_load(config_a), _load(config_b))


@mcp.tool()
def search(text: str, config: str | None = None, limit: int = 50) -> list[dict]:
    """Search text across all the configuration's XML files (property names and values).
    Useful for anything the other tools don't cover."""
    return _load(config).search(text, limit)


@mcp.tool()
def list_files(config: str | None = None) -> list[dict]:
    """Files contained in the configuration and their type."""
    return _load(config).list_files()


@mcp.tool()
def get_raw_xml(path: str, config: str | None = None, element_class: str | None = None,
                depth: int = 3, limit: int = 20) -> list[dict]:
    """Raw content of a configuration XML file (path from list_files). `element_class` returns
    only elements of that class (e.g. 'LedAlarm'); `depth` limits the nesting levels."""
    c = _load(config)
    if path not in c.files:
        raise ToolError(f"'{path}' does not exist in the configuration. Use list_files.")
    return c.raw(path, element_class, depth, limit)


@mcp.tool()
def check_cff(config: str | None = None) -> list[dict]:
    """Check the integrity of the .cff files (what gets transmitted to the dash): lengths and checksums."""
    return _load(config).check_cff()


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
