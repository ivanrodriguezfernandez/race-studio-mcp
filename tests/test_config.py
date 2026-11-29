from pathlib import Path

import pytest

from rs3mcp import Config, cff
from rs3mcp.config import colorref, diff

SAMPLE = Path(__file__).parent.parent / "samples" / "MXS 1.x Strada Lotus V3-7.zconf2"


@pytest.fixture(scope="module")
def cfg() -> Config:
    if not SAMPLE.exists():
        pytest.skip("sample configuration missing (not published)")
    return Config.open(SAMPLE)


def test_summary(cfg):
    s = cfg.summary()
    assert s["name"] == "MXS 1.x Strada Lotus V3-7"
    assert s["device"] == "MXS 1.2 Strada"
    assert s["channels_by_source"]["CAN1 Stream"] == 25


def test_channels_ecu_can(cfg):
    rpm = next(c for c in cfg.channels("CAN1") if c["name"] == "ECU_RPM")
    assert rpm["can"] == {"id": "0x00000660", "start_bit": 8, "bit_length": 16}


# Expected values below were checked against Race Studio 3.85.18 with this configuration imported.

def test_channels_as_shown_in_rs3(cfg):
    ch = {c["name"]: c for c in cfg.channels()}
    assert (ch["RPM"]["unit"], ch["RPM"]["frequency_hz"], ch["RPM"]["enabled"]) == ("rpm", 20, False)
    assert (ch["EGT"]["unit"], ch["EGT"]["frequency_hz"]) == ("C", 5)
    assert (ch["LoggerTemp"]["unit"], ch["LoggerTemp"]["frequency_hz"]) == ("C", 1)
    assert (ch["Odometer"]["unit"], ch["Odometer"]["frequency_hz"]) == ("km", "event")
    assert ch["ECU_ECT"]["label"] == "H2O TEMP"
    assert "label" not in ch["Right_Blink"]


def test_math_condition_or(cfg):
    sr = next(m for m in cfg.math_channels() if m["name"] == "StartRec")
    assert sr["description"] == "1 when (ECU_RPM > 850 OR Speed > 10), else 0"


def test_math_condition_and_with_time(cfg):
    m = next(m for m in cfg.math_channels() if m["name"] == "LOW_OIL_PRES")
    assert m["description"] == "1 when (Oil_Press < 0.7 for 1 s AND ECU_RPM > 500), else 0"
    assert m["rs3_tab"] == "Shift Lights and Alarms"


def test_math_formula(cfg):
    m = next(m for m in cfg.math_channels() if m["name"] == "Oil_Press")
    assert m["description"] == "Oil_Press = ECU_ANALOG2 * 0.0025 + -1.25"
    assert (m["rs3_tab"], m["unit"], m["frequency_hz"]) == ("Math Channels", "bar", 10)
    assert "warning" not in m


def test_math_polynomial_warns_about_rs3_editor(cfg):
    m = next(m for m in cfg.math_channels() if m["name"] == "Oil_Temp")
    assert "warning" in m
    assert m["description"].startswith("Oil_Temp = ((((((-0.819307 * ECU_ANALOG3 * 0.001 + 12.7987)")


def test_multistate_priority_and_default(cfg):
    alt = next(m for m in cfg.math_channels() if m["name"] == "Alternator_St")
    assert alt["rs3_tab"] == "Icons Manager"
    assert alt["default"] is None
    assert [s["value"] for s in alt["states"]] == [3, 2, 1]
    vtec = next(m for m in cfg.math_channels() if m["name"] == "VTEC1")
    assert vtec["default"] == 0


def test_alarms_grouped_by_condition(cfg):
    alarms = cfg.alarms()
    assert [a["name"] for a in alarms[:4]] == ["LOW OIL PRES 3k", "LOW OIL PRES", "OIL TEMP HIGH", "HOT ECT"]
    hot = next(a for a in alarms if a["trigger"] == "HOT_ECT")
    assert hot["condition"] == "1 when ECU_ECT > 110, else 0"
    assert hot["outputs"] == [
        {"type": "led", "led": 6, "color": "#FF0000", "mode": "fast blinking"},
        {"type": "popup", "text": "HIGH ECT 110c", "duration_s": 5, "background_color": "#FF0000"},
        {"type": "display_color", "channel": "ECU ECT", "color": "#FF0000"},
    ]
    blinker = next(a for a in alarms if a["trigger"] == "BLINKER_LEFT")
    assert blinker["outputs"][0]["mode"] == "slow blinking"
    assert all(a["condition"] for a in alarms)


def test_shift_lights(cfg):
    sl = cfg.shift_lights()
    assert sl["use"] == "gear shift lights"
    leds = sl["lists"][0]["leds"]
    assert leds[0] == {"led": 1, "on_rpm": 4700, "color": "#00FF00"}
    assert [(l["on_rpm"], l["color"]) for l in leds[6:]] == [
        (8100, "#0000FF"), (8150, "#0000FF"), (8200, "#0000FF"), (8250, "#FF0000")]


def test_can_output(cfg):
    out = next(o for o in cfg.can_outputs() if o["feature"] == "CAN Output1")
    assert (out["bitrate"], out["termination_120ohm"]) == (500000, True)
    assert [t["id"] for t in out["frames"]][:3] == ["0x6E8", "0x6E9", "0x6EA"]
    gps = next(f for f in out["frames"] if f["id"] == "0x6F9")
    assert gps["frequency_hz"] == 10
    assert [(s["channel"], s["bytes"], s.get("byte_order")) for s in gps["signals"]] == [
        ("GPS_Speed", "0-1", "big-endian (HL)"), ("Heading", "2-3", "big-endian (HL)"), ("Sats_Number", "4", None)]


def test_pages(cfg):
    pages = cfg.pages()
    assert [p["page"] for p in pages] == ["stage1", "Page 2", "Page 3", "Page 4", "Page 5", "Page 6"]
    widgets = [w for w in pages[0]["widgets"] if w.get("channel")]
    assert widgets[0]["channel"] == "ECU_RPM"
    assert next(w for w in widgets if w["channel"] == "ECU_ECT")["label"] == "H2O TEMP"


def test_parameters(cfg):
    p = cfg.parameters()
    assert (p["hold_lap_time_s"], p["lap_detection"], p["gps_track_width_m"]) == (8, "GPS beacon", 10)


def test_cff_checksums_valid(cfg):
    assert all(r["bad_checksums"] == 0 for r in cfg.check_cff())


def test_cff_build_roundtrip():
    block = cff.build("DAL ", b"\r\nk=v|\r\n")
    (b,) = cff.parse(block)
    assert b.ok and b.fields == {"k": "v"}


def test_colorref():
    assert colorref("255") == "#FF0000"
    assert colorref("65280") == "#00FF00"


def test_diff_identical(cfg):
    assert diff(cfg, cfg) == {}


def test_diff_detects_threshold_change(cfg):
    files = dict(cfg.files)
    path = next(f for f in files if f.endswith(".aimcfg"))
    files[path] = files[path].replace(b"c110;o40;", b"c105;o40;").replace(
        b'<p n="CondSoglia1">110</p>', b'<p n="CondSoglia1">105</p>'
    )
    changed = diff(cfg, Config(files, "modified"))["math_channels"]["changed"]
    assert changed["HOT_ECT"]["description"]["after"] == "1 when ECU_ECT > 105, else 0"


def test_stream_channels_missing_from_channel_list(cfg):
    """Race Studio 3.85 exports leave ECU/CAN2 channels out of the .aimcfg channel list."""
    import xml.etree.ElementTree as ET

    files = dict(cfg.files)
    path = next(f for f in files if f.endswith(".aimcfg"))
    root = ET.fromstring(files[path])
    channel_list = root.find(".//e[@c='ChannelsList']")
    for ch in list(channel_list):
        if ch.findtext("p[@n='ChTipoFeatCont']") in ("12", "14"):
            channel_list.remove(ch)
    files[path] = ET.tostring(root)
    export = Config(files, "3.85-style export")

    assert not any(c["source"] == "CAN1 Stream" and c.get("listed", True) for c in export.channels())
    ecu = {c["name"]: c for c in export.channels("CAN1")}
    assert ecu["ECU_ECT"]["listed"] is False
    assert ecu["ECU_ECT"]["label"] == "H2O TEMP"
    assert "warnings" in export.summary()
    assert "warnings" not in cfg.summary()
