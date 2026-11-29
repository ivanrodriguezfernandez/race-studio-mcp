"""MCP server for AiM Race Studio 3 configurations.

Usage: rs3mcp [FOLDER ...]

Where it looks for configurations (.zconf2 files and Race Studio 3 cfg_* folders):
- the FOLDER arguments, if any (e.g. folders picked in Claude Desktop's extension settings)
- RS3_CONFIG_DIR, if set: folders separated by the OS path separator (';' on Windows, ':' elsewhere)
- otherwise ./samples and, on Windows, Race Studio 3's own folder (<install dir>\\user\\cfgs)
"""

from __future__ import annotations

import os
import sys
import zipfile
from pathlib import Path

from mcp.server.mcpserver import Image, MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from . import __version__
from .config import Config, diff

mcp = MCPServer(
    "race-studio-3",
    version=__version__,
    instructions=(
        "Tools for reading AiM dash/logger configurations (Race Studio 3). "
        "Start with list_configs and get_summary. list_configs finds the configurations of the "
        "local Race Studio 3 installation (Windows) and those in RS3_CONFIG_DIR. The `config` "
        "parameter accepts a path to a .zconf2, an RS3 cfg_* folder, or a path from list_configs. "
        "Output was checked against Race Studio 3.85.18 with a real configuration imported. "
        "Condition thresholds are in the channel's internal units, which can differ from its "
        "display unit (Ext_Battery: thresholds in mV, shown as V in Race Studio 3). "
        "ECU channels (CAN1/CAN2 Stream) come from an encrypted protocol: their names and CAN "
        "IDs are known, but not the protocol name (Race Studio 3 shows it in the ECU Stream tab)."
    ),
)


def _rs3_cfgs_dirs() -> list[Path]:
    """Race Studio 3's own configuration folders on Windows: <install dir>\\user\\cfgs."""
    if sys.platform != "win32":
        return []
    import winreg

    locations = []
    uninstall = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"
    for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
        try:
            root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, uninstall, 0, winreg.KEY_READ | view)
        except OSError:
            continue
        with root:
            for i in range(winreg.QueryInfoKey(root)[0]):
                try:
                    with winreg.OpenKey(root, winreg.EnumKey(root, i)) as app:
                        name = winreg.QueryValueEx(app, "DisplayName")[0]
                        if name.replace(" ", "").lower().startswith("racestudio3"):
                            locations.append(winreg.QueryValueEx(app, "InstallLocation")[0])
                except OSError:
                    continue
    locations.append(r"C:\AIM_SPORT\RaceStudio3")  # default install folder
    dirs: list[Path] = []
    for location in locations:
        cfgs = Path(location) / "user" / "cfgs"
        if cfgs.is_dir() and cfgs not in dirs:
            dirs.append(cfgs)
    return dirs


_extra_dirs: list[Path] = []  # FOLDER arguments


def _dirs() -> list[Path]:
    if raw := os.environ.get("RS3_CONFIG_DIR"):
        base = [Path(d).expanduser() for d in raw.split(os.pathsep) if d]
    else:
        base = [Path.cwd() / "samples", *_rs3_cfgs_dirs()]
    return [*_extra_dirs, *(d for d in base if d not in _extra_dirs)]


def _stamp(p: Path) -> float:
    """Modification time; for a cfg_* folder the newest file in it (Race Studio 3 edits files in place)."""
    if p.is_dir():
        return max((f.stat().st_mtime for f in p.rglob("*") if f.is_file()), default=p.stat().st_mtime)
    return p.stat().st_mtime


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
    key = (str(p.resolve()), _stamp(p))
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
    """List available configurations: those of the local Race Studio 3 installation (its "All
    Configurations" list, on Windows) plus .zconf2 files and cfg_* folders in RS3_CONFIG_DIR."""
    out = []
    for p in _find_configs():
        try:
            c = _load(str(p))
            item = {"config": str(p), "name": c.cfg.get("Name"), "device": c.device.get("Type"),
                    "last_modified": c.cfg.get("LastModDate")}
            if c.cfg.get("Trashed") == "1":
                item["in_trash"] = True  # in Race Studio 3's Trash
            out.append(item)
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
    args = sys.argv[1:]
    if args[:1] in (["--version"], ["-V"]):
        print(f"rs3mcp {__version__}")
        return
    # Skip empty or unsubstituted values: a host may pass "${user_config...}" when nothing was picked
    _extra_dirs.extend(Path(a).expanduser() for a in args if a.strip() and not a.startswith("${"))
    mcp.run()


if __name__ == "__main__":
    main()
