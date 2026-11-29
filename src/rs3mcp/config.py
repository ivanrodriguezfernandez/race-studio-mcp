"""Reading Race Studio 3 configurations.

A configuration can be opened from:
- a .zconf2 file (ZIP exported from RS3), or
- an RS3 cfg_* folder (``<install>/user/cfgs/cfg_...``).

The meaning of some numeric codes was inferred from real configurations;
unverified ones are returned raw (e.g. ``op9``).
"""

from __future__ import annotations

import re
import zipfile
from functools import cached_property
from pathlib import Path, PurePosixPath

from . import cff
from .xmlnode import Node, parse

XML_SUFFIXES = (".xml", ".aimcfg", ".aimdev2")

# Features that bring channels from an ECU or CAN device (their protocol files are encrypted)
STREAM_FEATURE = re.compile(r"^(CAN\d(V2)?|KLine\d|RS232_\d) Stream$")

# Feature.TypeCode / Canale.ChTipoFeatCont -> channel source
# (filled in from the device's actual features; this is the fallback)
FEATURE_FALLBACK = {"1": "Channels", "5": "MathChannels", "12": "CAN2 Stream", "14": "CAN1 Stream"}

# Formula math channels: MathOpItemOperaz (verified against real polynomials)
MATH_OPS = {"5": "+", "7": "*"}

# CondizBool.CondCodeOp
COND_OPS = {"1": ">", "2": "<", "5": "=", "6": "between"}

# RelazOperator between conditions
REL_OPS = {"1": "AND", "2": "OR"}

# LedAlarm.LEDVisMode (verified in Race Studio 3's alarm editor)
LED_MODES = {"0": "continuously", "1": "slow blinking", "2": "fast blinking"}

# ShiftLights GConfParam.ShiftLightsUseMode (verified: 0 = "Use as gear shift lights")
SHIFT_LIGHT_USE = {"0": "gear shift lights"}

EVENT_DRIVEN = 4294967295  # 0xFFFFFFFF in sampling fields: "auto (event)" in Race Studio 3

# Alarm outputs: (feature, element class)
ALARM_SOURCES = (
    ("Triggered LEDs", "LedAlarm"),
    ("Triggered Msgs", "TextAlarm"),
    ("Triggered PopupMsgs", "PopupTextAlarm"),
    ("Triggered Display Measures", "ClrMeasAlarm"),
)


def _norm(name: str) -> str:
    """Alarm triggers refer to math channels by name, sometimes with spaces instead of underscores."""
    return name.replace(" ", "_").lower()


def colorref(value: str) -> str:
    """Windows color (0x00BBGGRR as an integer) -> '#RRGGBB'."""
    try:
        v = int(value)
    except ValueError:
        return value
    return "#{:02X}{:02X}{:02X}".format(v & 0xFF, (v >> 8) & 0xFF, (v >> 16) & 0xFF)


def _num(value: str) -> int | float | str:
    try:
        f = float(value)
    except ValueError:
        return value
    return int(f) if f.is_integer() else f


def _frequency_hz(period_us: str) -> int | float | str | None:
    """Channel sampling period in microseconds (Canale.IuS) -> Hz, as Race Studio 3 shows it."""
    try:
        period = int(period_us)
    except ValueError:
        return None
    if period in (0, EVENT_DRIVEN):
        return "event"
    hz = 1_000_000 / period
    return int(hz) if hz.is_integer() else round(hz, 3)


def _signal_bytes(start_bit: int, length: int, flags: str) -> tuple[str, str | None]:
    """Byte span and byte order of a CAN output signal.

    With CFlg=0 (shown as "HL", big-endian, in Race Studio 3) sBit points at the least
    significant byte, which is the last one: a 32-bit signal with sBit=24 covers bytes 0-3.
    """
    n = max(1, length // 8)
    if n == 1:
        return str(start_bit // 8), None
    if flags == "0":
        last = start_bit // 8
        return f"{last - n + 1}-{last}", "big-endian (HL)"
    first = start_bit // 8
    return f"{first}-{first + n - 1}", f"unverified (CFlg={flags})"


def _display_label(node: Node) -> str | None:
    """Custom label shown by Race Studio 3 / the dash, when it differs from the channel name."""
    label = node.get("LabelLongName")
    return label if label and label != node.get("LongName").replace("_", " ") else None


class Config:
    def __init__(self, files: dict[str, bytes], source: str):
        self.files = files
        self.source = source
        self._xml_cache: dict[str, Node] = {}

    # ---------------------------------------------------------------- loading
    @classmethod
    def open(cls, path: str | Path) -> "Config":
        p = Path(path).expanduser()
        if p.is_dir():
            return cls.from_dir(p)
        with zipfile.ZipFile(p) as z:
            files = {n: z.read(n) for n in z.namelist() if not n.endswith("/")}
        return cls(files, str(p))

    @classmethod
    def from_dir(cls, d: Path) -> "Config":
        cfg_dirs = [d] if any(d.glob("*.aimcfg")) else [x for x in d.iterdir() if any(x.glob("*.aimcfg"))]
        if not cfg_dirs:
            raise FileNotFoundError(f"No .aimcfg found in {d}")
        cfg_dir = cfg_dirs[0]
        files = {
            f.relative_to(cfg_dir.parent).as_posix(): f.read_bytes()
            for f in cfg_dir.rglob("*") if f.is_file()
        }
        return cls(files, str(cfg_dir))

    def xml(self, path: str) -> Node:
        if path not in self._xml_cache:
            self._xml_cache[path] = parse(self.files[path])
        return self._xml_cache[path]

    def _resolve(self, rs3_path: str) -> str | None:
        """Internal paths start with 'user/cfgs/'; inside the ZIP they don't."""
        rel = rs3_path.removeprefix("user/cfgs/")
        if rel in self.files:
            return rel
        # some features are stored encrypted with another extension (.c1.xml -> .c1.xc1)
        stem = rel.rsplit(".", 1)[0]
        return next((f for f in self.files if f.rsplit(".", 1)[0] == stem), None)

    # -------------------------------------------------------------- structure
    @cached_property
    def cfg(self) -> Node:
        path = next(f for f in self.files if f.endswith(".aimcfg"))
        return self.xml(path).child("Cfg")

    @cached_property
    def device(self) -> Node:
        path = next(f for f in self.files if f.endswith(".aimdev2"))
        return self.xml(path).child("Device")

    @cached_property
    def features(self) -> dict[str, dict]:
        out = {}
        for f in self.device.childs("Feature"):
            path = self._resolve(f.get("File"))
            out[f.get("Type")] = {
                "type": f.get("Type"),
                "type_code": f.get("TypeCode"),
                "selected": f.get("IsSelected") == "1",
                "file": path,
                "readable": bool(path and path.endswith(".xml")),
            }
        return out

    def feature_xml(self, ftype: str) -> Node | None:
        f = self.features.get(ftype)
        if not f or not f["readable"]:
            return None
        return self.xml(f["file"]).find("GConfParam")

    @cached_property
    def _feature_names(self) -> dict[str, str]:
        names = dict(FEATURE_FALLBACK)
        names.update({f["type_code"]: t for t, f in self.features.items()})
        return names

    @cached_property
    def _channels_raw(self) -> list[Node]:
        lst = self.cfg.child("ChannelsList")
        return lst.childs("Canale") if lst else []

    @cached_property
    def _referenced_stream_channels(self) -> dict[str, Node]:
        """ECU/CAN stream channels mentioned by other features but missing from the channel list.

        Exports from Race Studio 3.85 leave the stream channels out of the .aimcfg channel list
        (they live only in the encrypted stream files); alarms, displays and CAN output still name
        the ones they use.
        """
        listed = {ch.get("LongName") for ch in self._channels_raw}
        stream_codes = {f["type_code"] for t, f in self.features.items() if STREAM_FEATURE.match(t)}
        refs: dict[str, Node] = {}
        for f in self.files:
            if not f.endswith(XML_SUFFIXES):
                continue
            for n in self.xml(f).iter():
                name = n.get("LongName")
                if name and name not in listed and n.get("ChTipoFeatCont") in stream_codes:
                    refs.setdefault(name, n)
        return refs

    # ---------------------------------------------------------------- queries
    def summary(self) -> dict:
        c = self.cfg
        ver = c.child("CfgVersioning")
        history = [
            {"date": v.get("Date"), "operation": v.get("OpLabel"), "rs3_version": v.get("AppVerLabel")}
            for v in (ver.childs("CfgAppVer") if ver else [])
        ]
        by_source: dict[str, int] = {}
        for ch in self.channels():
            by_source[ch["source"]] = by_source.get(ch["source"], 0) + 1
        warnings = []
        if refs := self._referenced_stream_channels:
            sources = sorted({self._feature_names.get(r.get("ChTipoFeatCont"), "?") for r in refs.values()})
            warnings.append(
                f"The channel list of this file leaves out the {', '.join(sources)} channels (Race Studio 3.85 "
                f"exports keep them only in the encrypted stream files). get_channels includes the {len(refs)} "
                "that alarms, displays or CAN output refer to, marked listed=false; the rest are not readable."
            )
        return {
            "name": c.get("Name"),
            "notes": c.get("Notes").replace("\r\n", "\n"),
            "device": self.device.get("Type"),
            "created": c.get("Creation"),
            "last_modified": c.get("LastModDate"),
            "last_transmitted": c.get("LastTx"),
            "history": history,
            "channels_by_source": by_source,
            "features": [
                t if f["readable"] else f"{t} (encrypted, not readable)"
                for t, f in self.features.items() if f["selected"]
            ],
            **({"warnings": warnings} if warnings else {}),
        }

    def channels(self, source: str | None = None) -> list[dict]:
        out = []
        for ch in self._channels_raw:
            src = self._feature_names.get(ch.get("ChTipoFeatCont"), ch.get("ChTipoFeatCont"))
            if source and source.lower() not in src.lower():
                continue
            sens = ch.child("SENS")
            conv = ch.child("CANUserConv")
            # UIV is the unit Race Studio 3 displays; the others are fallbacks for older files
            unit = (ch.get("UIV").strip()
                    or (conv.get("dvOutUnit") if conv else "")
                    or (sens.get("UIB") if sens else ""))
            item = {
                "id": int(ch.get("CfgChId") or 0),
                "name": ch.get("LongName"),
                "short_name": ch.get("ShortName"),
            }
            if label := _display_label(ch):
                item["label"] = label
            item |= {
                "source": src,
                "unit": unit,
                "frequency_hz": _frequency_hz(ch.get("IuS")),
                "enabled": ch.get("ChAbil") == "1",
                "logged": ch.get("ChMemo") == "1",
                "decimals": _num(ch.get("NumDec")),
            }
            if sens and sens.get("gettext_NAME"):
                item["sensor"] = sens.get("gettext_NAME")
            canp = ch.child("CANP")
            if canp:
                item["can"] = {
                    "id": canp.get("CID"),
                    "start_bit": int(canp.get("sBit") or 0),
                    "bit_length": int(canp.get("bLen") or 0),
                }
            out.append(item)
        for name, ref in self._referenced_stream_channels.items():
            src = self._feature_names.get(ref.get("ChTipoFeatCont"), ref.get("ChTipoFeatCont"))
            if source and source.lower() not in src.lower():
                continue
            item = {"id": int(ref.get("CfgChId") or 0), "name": name, "short_name": ref.get("ShortName")}
            if label := _display_label(ref):
                item["label"] = label
            out.append(item | {"source": src, "listed": False})
        return out

    # --- math channels
    @staticmethod
    def _cond_text(cb: Node) -> str:
        if cb.get("CondAlwaysTrue") == "1":
            return "always"
        if cb.get("CondAlwaysFalse") == "1":
            return "never"
        cc = cb.child("CondCanale")
        ch = cc.get("LongName") if cc else "?"
        op = cb.get("CondCodeOp")
        s1, s2 = _num(cb.get("CondSoglia1")), _num(cb.get("CondSoglia2"))
        if op == "6":
            txt = f"{ch} between {s1} and {s2}"
        elif op == "5":
            formula = cb.get("Formula")
            text = cb.get("CondSogliaTesto1") or next(
                (t[2:] for t in formula.split(";") if t.startswith("zc")), str(s1)
            )
            txt = f"{ch} = {text}"
        elif op in COND_OPS:
            txt = f"{ch} {COND_OPS[op]} {s1}"
        else:
            txt = f"{ch} op{op} {s1}"
        if cb.get("CondOpposta") == "1":
            txt = f"NOT ({txt})"
        t_on, t_off = _num(cb.get("CondTimeOn")), _num(cb.get("CondTimeOff"))
        if t_on:
            txt += f" for {t_on} s"
        if t_off:
            txt += f" (held {t_off} s after clearing)"
        return txt

    @classmethod
    def _rel_text(cls, rel: Node) -> str:
        op = f" {REL_OPS.get(rel.get('RelazOperator'), 'op' + rel.get('RelazOperator'))} "
        parts: list[str] = []
        for container in rel.children:
            for c in container.children:
                if c.cls == "CondizBool":
                    parts.append(cls._cond_text(c))
                elif c.cls.startswith("Relaz"):
                    parts.append(cls._rel_text(c))
        if not parts:
            return "?"
        return parts[0] if len(parts) == 1 else "(" + op.join(parts) + ")"

    @staticmethod
    def _formula_text(desc: Node) -> str:
        """Formulas are stored in reverse Polish notation (operands, then operator)."""
        prec = {"+": 1, "*": 2}
        stack: list[tuple[str, int]] = []  # (expression, precedence)
        for it in desc.childs("MathOpItem"):
            kind = it.get("MathOpItemType")
            if kind == "2":
                m = it.child("MathOpItemMisura")
                stack.append((m.get("LongName") if m else "?", 9))
            elif kind == "3":
                stack.append((str(_num(it.get("MathOpItemCostante"))), 9))
            elif kind == "1":
                op = MATH_OPS.get(it.get("MathOpItemOperaz"), "op" + it.get("MathOpItemOperaz"))
                p = prec.get(op, 0)
                b = stack.pop() if stack else ("?", 9)
                a = stack.pop() if stack else ("?", 9)
                wrap = lambda e: e[0] if e[1] >= p and p else f"({e[0]})"
                stack.append((f"{wrap(a)} {op} {wrap(b)}", p))
        return " ".join(e for e, _ in stack)

    @staticmethod
    def _is_linear(desc: Node) -> bool:
        """True for 'CH * a + b' formulas, the only kind Race Studio 3's editor shows faithfully."""
        items = desc.childs("MathOpItem")
        channels = sum(i.get("MathOpItemType") == "2" for i in items)
        constants = sum(i.get("MathOpItemType") == "3" for i in items)
        return len(items) <= 5 and channels == 1 and constants <= 2

    def _alarm_trigger_names(self) -> set[str]:
        names = set()
        for ftype, cls in ALARM_SOURCES:
            if (g := self.feature_xml(ftype)):
                names |= {_norm(a.get("MCDescr")) for a in g.iter(cls)}
        return names

    def math_channels(self) -> list[dict]:
        """Computed channels. Race Studio 3 shows each type in a different place:
        formula -> "Math Channels" tab, multistate -> "Icons Manager" (icon states),
        condition -> the alarm that uses it ("Shift Lights and Alarms")."""
        alarm_triggers = self._alarm_trigger_names()
        out = []
        for ch in self._channels_raw:
            if self._feature_names.get(ch.get("ChTipoFeatCont")) != "MathChannels":
                continue
            item: dict = {"id": int(ch.get("CfgChId") or 0), "name": ch.get("LongName"), "short_name": ch.get("ShortName")}
            if label := _display_label(ch):
                item["label"] = label
            rel = ch.child("RelazMultiStato")
            desc = ch.child("MathOpDesc")
            if rel and rel.child("MapRelazBoolMultiStato") and rel.child("MapRelazBoolMultiStato").children:
                statuses = {
                    s.get("StatusKey"): s for s in (rel.child("MapDatiSingleStatus") or Node("x")).childs("DatiSingleStatus")
                }
                states = []
                for r in rel.child("MapRelazBoolMultiStato").children:
                    st = statuses.get(r.get("MapKeyRelaz"))
                    states.append({
                        "value": _num(st.get("StatusVal")) if st else 1,
                        "label": st.get("StatusLabel") if st else "",
                        "when": self._rel_text(r) if r.cls != "RelazCondizBool" or len(r.children[0].children) != 1
                        else self._cond_text(r.children[0].children[0]),
                    })
                if rel.get("IsTrueMS") == "1":
                    # Verified against the compiled formula (.cff, operator o61) and Race Studio 3's
                    # "priority" arrow: the first entry is the fallback, then the first state whose
                    # condition holds wins.
                    item["type"] = "multistate"
                    item["rs3_tab"] = "Icons Manager"
                    if states and states[0]["when"] in ("always", "never"):
                        default, *states = states
                        item["default"] = None if default["when"] == "never" else default["value"]
                    item["states"] = states
                    item["evaluation"] = "first state whose condition holds wins, otherwise the default"
                else:
                    item["type"] = "condition"
                    used = _norm(ch.get("LongName")) in alarm_triggers
                    item["rs3_tab"] = "Shift Lights and Alarms" if used else "internal"
                    item["states"] = states
                    if len(states) == 1:
                        item["description"] = f"{states[0]['value']} when {states[0]['when']}, else 0"
            elif desc and desc.children:
                item["type"] = "formula"
                item["rs3_tab"] = "Math Channels"
                item["description"] = f"{ch.get('LongName')} = {self._formula_text(desc)}"
                item["unit"] = ch.get("UIV").strip()
                item["frequency_hz"] = _frequency_hz(ch.get("IuS"))
                if not self._is_linear(desc):
                    item["warning"] = (
                        "Not a linear correction. Race Studio 3's editor shows it as 'Linear Correction' "
                        "with only the first two coefficients; saving it from there would replace this formula."
                    )
            else:
                item["type"] = "internal"
            out.append(item)
        return out

    # --- alarms
    def alarms(self) -> list[dict]:
        """Alarms as Race Studio 3's "Shift Lights and Alarms" tab shows them: one entry per
        triggering condition with all its outputs, highest priority first."""
        math = {_norm(m["name"]): m for m in self.math_channels()}
        alarms: dict[str, dict] = {}

        def alarm(n: Node) -> dict:
            name = n.get("MCDescr")
            m = math.get(_norm(name), {})
            a = alarms.setdefault(_norm(name), {
                "name": m.get("label") or name.replace("_", " "),
                "trigger": m.get("name", name),
                "condition": m.get("description") or m.get("states"),
                "enabled": False,
                "priority": 0,
                "outputs": [],
            })
            a["enabled"] |= n.get("AlarmAbilitato") == "1"
            a["priority"] = max(a["priority"], int(n.get("AlarmPriority") or 0))
            return a

        if (g := self.feature_xml("Triggered LEDs")):
            for n in g.iter("LedAlarm"):
                mode = n.get("LEDVisMode")
                alarm(n)["outputs"].append({"type": "led", "led": int(n.get("LEDNum") or 0),
                                            "color": colorref(n.get("LEDColor")), "mode": LED_MODES.get(mode, mode)})
        if (g := self.feature_xml("Triggered Msgs")):
            for n in g.iter("TextAlarm"):
                alarm(n)["outputs"].append({"type": "message", "text": n.get("AlarmText"),
                                            "text_color": colorref(n.get("TextColor")),
                                            "background_color": colorref(n.get("TextBkgColor"))})
        if (g := self.feature_xml("Triggered PopupMsgs")):
            for n in g.iter("PopupTextAlarm"):
                alarm(n)["outputs"].append({"type": "popup", "text": n.get("AlarmText"),
                                            "duration_s": _num(n.get("PopupTextDuration")),
                                            "background_color": colorref(n.get("TextBkgColor"))})
        if (g := self.feature_xml("Triggered Display Measures")):
            for n in g.iter("ClrMeasAlarm"):
                alarm(n)["outputs"].append({"type": "display_color", "channel": n.get("ClrMeasChName"),
                                            "color": colorref(n.get("ClrMeasColor"))})
        return sorted(alarms.values(), key=lambda a: -a["priority"])

    # --- shift lights
    def shift_lights(self) -> dict:
        g = self.feature_xml("ShiftLights")
        if not g:
            return {}
        rpm = g.child("SLRpmCh")
        lists = []
        for i, lst in enumerate(g.childs("ElencoShiftLights")):
            leds = [
                {"led": int(s.get("LEDNum") or 0), "on_rpm": _num(s.get("SLSogliaOn")), "color": colorref(s.get("LEDColor"))}
                for s in lst.childs("ShiftLight")
            ]
            lists.append({"list": i + 1, "leds": leds,
                          "rpm_range": [_num(lst.get("ElSLLimCustMinY")), _num(lst.get("ElSLLimCustMaxY"))]})
        blink = [_num(b.get("SLSogliaOn")) for b in g.iter("SLAllBlink")]
        use = g.get("ShiftLightsUseMode")
        return {
            "use": SHIFT_LIGHT_USE.get(use, f"mode {use}"),
            "rpm_channel": (rpm.get("LongName") or rpm.get("CHID")) if rpm else "",
            "lists": lists,
            "all_blink_rpm": blink[0] if blink else None,
        }

    # --- CAN output
    def can_outputs(self) -> list[dict]:
        out = []
        for ftype in self.features:
            if not ftype.startswith("CAN Output") and not ftype.startswith("CanO_"):
                continue
            g = self.feature_xml(ftype)
            if not g:
                continue
            bus = g.child("BusConfiguration")
            frames: dict[str, list] = {}
            info: dict[str, dict] = {}
            for meta in g.iter("MetaCanale"):
                for c in meta.iter("Canale"):
                    canp = c.child("CANP")
                    if not canp:
                        continue
                    start, length = int(canp.get("sBit") or 0), int(canp.get("bLen") or 0)
                    span, order = _signal_bytes(start, length, canp.get("CFlg"))
                    # In CAN Output, IuS is the transmit rate in Hz (Race Studio 3 shows "[10 Hz]")
                    info.setdefault(canp.get("CID"), {"dlc": _num(canp.get("DLC")), "frequency_hz": _num(c.get("IuS"))})
                    signal = {"channel": c.get("LongName"), "bytes": span}
                    if order:
                        signal["byte_order"] = order
                    signal |= {"start_bit": start, "bit_length": length, "enabled": meta.get("Enabled", "1") == "1"}
                    frames.setdefault(canp.get("CID"), []).append(signal)
            out.append({
                "feature": ftype,
                "bitrate": _num(bus.get("bitrate")) if bus else None,
                "termination_120ohm": g.get("R120abil") == "1",
                "frames": [
                    {"id": cid, **info[cid], "signals": sorted(sigs, key=lambda s: int(s["bytes"].split("-")[0]))}
                    for cid, sigs in sorted(frames.items(), key=lambda kv: int(kv[0], 16))
                ],
            })
        return out

    # --- display pages
    def pages(self) -> list[dict]:
        g = self.feature_xml("Overlay2")
        if not g:
            return []
        out = []
        for pg in g.childs("GPageParam"):
            widgets = []
            for mk in pg.childs("GMaskParam"):
                ax = mk.child("Axis")
                kinds = [c.cls for c in mk.children if c.cls != "Axis"]
                w = {
                    "type": ", ".join(dict.fromkeys(kinds)),
                    "position": [_num(mk.get("XPOS")), _num(mk.get("YPOS"))],
                    "size": [_num(mk.get("WIDTH")), _num(mk.get("HEIGHT"))],
                }
                if ax and ax.get("lnm"):
                    # lnm is the label shown on screen; (fid, idf) identifies the channel
                    ch = self._channel_by_fid.get((ax.get("fid"), ax.get("idf")))
                    w["channel"] = ch.get("LongName") if ch else ax.get("lnm")
                    if ch and ax.get("lnm") != ch.get("LongName").replace("_", " "):
                        w["label"] = ax.get("lnm")
                    w["unit"] = ax.get("UDM")
                texts = [l.get("TEXT") for l in mk.childs("Label") if l.get("TEXT")]
                if texts:
                    w["texts"] = texts
                icons = [i.get("OVERLAY2_ICONA_FEATUREKEY") for i in mk.childs("AiM_Icona") if i.get("OVERLAY2_ICONA_FEATUREKEY")]
                if icons:
                    w["icons"] = icons
                widgets.append(w)
            out.append({"page": pg.get("PAGE_NAME"), "order": _num(pg.get("ORDINE")), "widgets": widgets})
        return sorted(out, key=lambda p: (not isinstance(p["order"], int), p["order"]))

    @cached_property
    def _channel_by_fid(self) -> dict[tuple[str, str], Node]:
        return {(ch.get("FID"), ch.get("IDFis")): ch for ch in self._channels_raw}

    def parameters(self) -> dict:
        g = self.feature_xml("ParametersNoRec")
        if not g:
            return {}
        raw = {k: v for k, v in g.props.items() if k not in ("CONF_NAME", "DATE_TIME")}
        seconds = lambda ms: _num(str(int(ms) / 1000))
        out: dict = {}
        # Verified against Race Studio 3's "Parameters" tab (Lap Detection)
        if raw.get("LapTimeShowing", "").isdigit():
            out["hold_lap_time_s"] = seconds(raw["LapTimeShowing"])
        if "BeaconDetGps" in raw:
            out["lap_detection"] = "GPS beacon" if raw["BeaconDetGps"] == "1" else "CAN optical beacon"
        if raw.get("BeaconDetGpsTh", "").isdigit():
            out["gps_track_width_m"] = seconds(raw["BeaconDetGpsTh"])  # stored in mm
        if raw.get("BeaconDetTrigTh", "").isdigit():
            out["optical_beacon_ignore_s"] = seconds(raw["BeaconDetTrigTh"])
        out["raw"] = raw
        return out

    def preview_png(self, large: bool = True) -> bytes | None:
        name = "_preview.png" if large else "preview.png"
        path = next((f for f in self.files if PurePosixPath(f).name == name), None)
        return self.files[path] if path else None

    # ------------------------------------------------------ free exploration
    def list_files(self) -> list[dict]:
        def kind(f: str) -> str:
            if f.endswith(XML_SUFFIXES):
                return "xml"
            if f.endswith(".cff"):
                return "cff (compiled for the dash)"
            if f.endswith((".png", ".tga")):
                return "image"
            if f.endswith((".fnt", ".tgz")):
                return "font/resource"
            return "binary/encrypted"
        return [{"path": f, "bytes": len(b), "type": kind(f)} for f, b in sorted(self.files.items())]

    def search(self, text: str, limit: int = 100) -> list[dict]:
        """Search property names and values across all XML files."""
        t = text.lower()
        hits = []
        for f in self.files:
            if not f.endswith(XML_SUFFIXES):
                continue

            def walk(n: Node, path: str):
                for k, v in n.props.items():
                    if t in k.lower() or t in v.lower():
                        hits.append({"file": f, "path": path, "property": k, "value": v[:300]})
                        if len(hits) >= limit:
                            return True
                return any(walk(c, f"{path}/{c.cls}") for c in n.children)

            if walk(self.xml(f), self.xml(f).cls):
                break
        return hits

    def raw(self, path: str, cls: str | None = None, depth: int = 3, limit: int = 20) -> list[dict]:
        root = self.xml(path)
        nodes = list(root.iter(cls))[:limit] if cls else [root]
        return [n.to_dict(depth) for n in nodes]

    def check_cff(self) -> list[dict]:
        def flatten(blocks: list[cff.Block]) -> list[cff.Block]:
            return [x for b in blocks for x in (b, *flatten(b.children))]

        out = []
        for f, data in sorted(self.files.items()):
            if f.endswith(".cff"):
                blocks = flatten(cff.parse(data))
                out.append({"file": f, "blocks": len(blocks),
                            "bad_checksums": sum(not b.ok for b in blocks)})
        return out

    # ---------------------------------------------------------------- compare
    def snapshot(self) -> dict[str, dict]:
        """Normalized view per section, keyed by a stable identifier (for comparing)."""
        return {
            "channels": {c["name"]: c for c in self.channels()},
            "math_channels": {m["name"]: m for m in self.math_channels()},
            "alarms": {a["trigger"]: a for a in self.alarms()},
            "shift_lights": {"config": self.shift_lights()},
            "can_output": {f"{o['feature']}:{t['id']}": t for o in self.can_outputs() for t in o["frames"]}
                          | {o["feature"]: {k: v for k, v in o.items() if k != "frames"} for o in self.can_outputs()},
            "parameters": {"config": self.parameters()},
        }


def diff(a: Config, b: Config) -> dict:
    sa, sb = a.snapshot(), b.snapshot()
    out = {}
    for section in sa.keys() | sb.keys():
        da, db = sa.get(section, {}), sb.get(section, {})
        added = sorted(db.keys() - da.keys())
        removed = sorted(da.keys() - db.keys())
        changed = {}
        for k in sorted(da.keys() & db.keys()):
            if da[k] != db[k]:
                if isinstance(da[k], dict) and isinstance(db[k], dict):
                    changed[k] = {f: {"before": da[k].get(f), "after": db[k].get(f)}
                                  for f in da[k].keys() | db[k].keys() if da[k].get(f) != db[k].get(f)}
                else:
                    changed[k] = {"before": da[k], "after": db[k]}
        if added or removed or changed:
            out[section] = {"added": added, "removed": removed, "changed": changed}
    return out
