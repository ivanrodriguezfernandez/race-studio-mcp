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
        "Output was checked against Race Studio 3.85.18 with a real configuration imported. "
        "Condition thresholds are in the channel's internal units, which can differ from its "
        "display unit (Ext_Battery: thresholds in mV, shown as V in Race Studio 3). "
        "ECU channels (CAN1/CAN2 Stream) come from an encrypted protocol: their names and CAN "
        "IDs are known, but not the protocol name (Race Studio 3 shows it in the ECU Stream tab)."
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
    """Configuration channels with display unit, sampling frequency (Hz, or "event") and, when
    set, the custom `label` shown on the dash. `source` filters by origin: 'Channels' (the
    logger's own inputs: GPS, analog, battery), 'CAN1 Stream' (ECU, "ECU Stream" tab in Race
    Studio 3), 'CAN2 Stream' (sensors on the second CAN bus), 'MathChannels'. `query` filters
    by name."""
    chs = _load(config).channels(source)
    if query:
        q = query.lower()
        chs = [c for c in chs if q in c["name"].lower() or q in c["short_name"].lower()]
    return chs


@mcp.tool()
def get_math_channels(config: str | None = None, name: str | None = None) -> list[dict]:
    """Computed channels with a human-readable definition. `type` and `rs3_tab` say where Race
    Studio 3 shows them: 'formula' ("Math Channels" tab; a `warning` flags formulas its editor
    cannot show faithfully), 'condition' (the condition of an alarm, "Shift Lights and Alarms";
    1 when true, else 0) and 'multistate' (icon states, "Icons Manager": the first state whose
    condition holds wins, otherwise `default`)."""
    ms = _load(config).math_channels()
    if name:
        ms = [m for m in ms if name.lower() in m["name"].lower()]
    return ms


@mcp.tool()
def get_alarms(config: str | None = None) -> list[dict]:
    """Alarms as Race Studio 3's "Shift Lights and Alarms" tab lists them, highest priority
    first: each has its triggering condition and its outputs (LED with color and mode
    continuously/slow blinking/fast blinking, text message, timed popup, color of a value
    on screen)."""
    return _load(config).alarms()


@mcp.tool()
def get_shift_lights(config: str | None = None) -> dict:
    """Shift lights: the rpm at which each LED turns on, colors, and the all-blink rpm."""
    return _load(config).shift_lights()


@mcp.tool()
def get_can_output(config: str | None = None) -> list[dict]:
    """Frames the dash transmits on CAN (CAN Output): bitrate, 120 ohm termination, and for
    each ID its transmit rate and signals with their bytes and byte order ("HL" = big-endian)."""
    return _load(config).can_outputs()


@mcp.tool()
def get_pages(config: str | None = None) -> list[dict]:
    """Dash display pages in order, with their widgets (channel shown and its on-screen label,
    position, texts, icons)."""
    return _load(config).pages()


@mcp.tool()
def get_parameters(config: str | None = None) -> dict:
    """General parameters ("Parameters" tab): lap detection method, GPS track width, how long
    the lap time is held on screen. `raw` has the untranslated values."""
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
