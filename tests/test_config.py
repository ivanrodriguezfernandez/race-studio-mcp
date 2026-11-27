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


def test_math_condition_or(cfg):
    sr = next(m for m in cfg.math_channels() if m["name"] == "StartRec")
    assert sr["description"] == "1 when (ECU_RPM > 850 OR Speed > 10), else 0"


def test_math_condition_and_with_time(cfg):
    m = next(m for m in cfg.math_channels() if m["name"] == "LOW_OIL_PRES")
    assert m["description"] == "1 when (Oil_Press < 0.7 for 1 s AND ECU_RPM > 500), else 0"


def test_math_formula(cfg):
    m = next(m for m in cfg.math_channels() if m["name"] == "Oil_Press")
    assert m["description"] == "Oil_Press = ECU_ANALOG2 * 0.0025 + -1.25"


def test_alarms_linked_to_conditions(cfg):
    alarms = cfg.alarms()
    popup = next(a for a in alarms if a["type"] == "popup" and a["trigger"] == "HOT_ECT")
    assert popup["text"] == "HIGH ECT 110c"
    assert popup["condition"] == "1 when ECU_ECT > 110, else 0"
    assert all(a["condition"] for a in alarms)


def test_shift_lights(cfg):
    leds = cfg.shift_lights()["lists"][0]["leds"]
    assert leds[0] == {"led": 1, "on_rpm": 4700, "color": "#00FF00"}


def test_can_output(cfg):
    out = next(o for o in cfg.can_outputs() if o["feature"] == "CAN Output1")
    assert out["bitrate"] == 500000
    assert [t["id"] for t in out["frames"]][:3] == ["0x6E8", "0x6E9", "0x6EA"]


def test_pages(cfg):
    pages = cfg.pages()
    assert len(pages) == 6
    assert pages[0]["widgets"][0]["channel"] == "ECU RPM"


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
