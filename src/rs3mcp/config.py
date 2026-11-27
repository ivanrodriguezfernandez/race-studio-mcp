"""Reading Race Studio 3 configurations.

A configuration can be opened from:
- a .zconf2 file (ZIP exported from RS3), or
- an RS3 cfg_* folder (``<install>/user/cfgs/cfg_...``).

The meaning of some numeric codes was inferred from real configurations;
unverified ones are returned raw (e.g. ``op9``).
"""

from __future__ import annotations

import zipfile
from functools import cached_property
from pathlib import Path, PurePosixPath

from . import cff
from .xmlnode import Node, parse

XML_SUFFIXES = (".xml", ".aimcfg", ".aimdev2")

# Feature.TypeCode / Canale.ChTipoFeatCont -> channel source
# (filled in from the device's actual features; this is the fallback)
FEATURE_FALLBACK = {"1": "Channels", "5": "MathChannels", "12": "CAN2 Stream", "14": "CAN1 Stream"}

# Formula math channels: MathOpItemOperaz (verified against real polynomials)
MATH_OPS = {"5": "+", "7": "*"}

# CondizBool.CondCodeOp
COND_OPS = {"1": ">", "2": "<", "5": "=", "6": "between"}

# RelazOperator between conditions
REL_OPS = {"1": "AND", "2": "OR"}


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
        }

    def channels(self, source: str | None = None) -> list[dict]:
        out = []
        for ch in self._channels_raw:
            src = self._feature_names.get(ch.get("ChTipoFeatCont"), ch.get("ChTipoFeatCont"))
            if source and source.lower() not in src.lower():
                continue
            sens = ch.child("SENS")
            conv = ch.child("CANUserConv")
            unit = (conv.get("dvOutUnit") if conv else "") or (sens.get("UIB") if sens else "")
            item = {
                "id": int(ch.get("CfgChId") or 0),
                "name": ch.get("LongName"),
                "short_name": ch.get("ShortName"),
                "source": src,
                "unit": unit,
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

    def math_channels(self) -> list[dict]:
        out = []
        for ch in self._channels_raw:
            if self._feature_names.get(ch.get("ChTipoFeatCont")) != "MathChannels":
                continue
            item: dict = {"id": int(ch.get("CfgChId") or 0), "name": ch.get("LongName"), "short_name": ch.get("ShortName")}
            rel = ch.child("RelazMultiStato")
            desc = ch.child("MathOpDesc")
            if rel and rel.child("MapRelazBoolMultiStato") and rel.child("MapRelazBoolMultiStato").children:
                statuses = {
                    s.get("StatusKey"): s for s in (rel.child("MapDatiSingleStatus") or Node("x")).childs("DatiSingleStatus")
                }
                item["type"] = "multistate" if rel.get("IsTrueMS") == "1" else "condition"
                states = []
                for r in rel.child("MapRelazBoolMultiStato").children:
                    st = statuses.get(r.get("MapKeyRelaz"))
                    states.append({
                        "value": _num(st.get("StatusVal")) if st else 1,
                        "label": st.get("StatusLabel") if st else "",
                        "when": self._rel_text(r) if r.cls != "RelazCondizBool" or len(r.children[0].children) != 1
                        else self._cond_text(r.children[0].children[0]),
                    })
                item["states"] = states
                if item["type"] == "condition" and len(states) == 1:
                    item["description"] = f"{states[0]['value']} when {states[0]['when']}, else 0"
            elif desc and desc.children:
                item["type"] = "formula"
                item["description"] = f"{ch.get('LongName')} = {self._formula_text(desc)}"
            else:
                item["type"] = "internal"
            out.append(item)
        return out

    # --- alarms
    def alarms(self) -> list[dict]:
        norm = lambda x: x.replace(" ", "_").lower()
        math = {norm(m["name"]): m for m in self.math_channels()}

        def trigger(n: Node) -> dict:
            name = n.get("MCDescr")
            m = math.get(norm(name), {})
            return {
                "enabled": n.get("AlarmAbilitato") == "1",
                "trigger": name,
                "condition": m.get("description") or m.get("states"),
                "priority": int(n.get("AlarmPriority") or 0),
            }

        out = []
        if (g := self.feature_xml("Triggered LEDs")):
            for a in g.iter("LedAlarm"):
                out.append({"type": "led", **trigger(a), "led": int(a.get("LEDNum") or 0),
                            "color": colorref(a.get("LEDColor")), "visual_mode": a.get("LEDVisMode")})
        if (g := self.feature_xml("Triggered Msgs")):
            for a in g.iter("TextAlarm"):
                out.append({"type": "message", **trigger(a), "text": a.get("AlarmText"),
                            "text_color": colorref(a.get("TextColor")), "background_color": colorref(a.get("TextBkgColor"))})
        if (g := self.feature_xml("Triggered PopupMsgs")):
            for a in g.iter("PopupTextAlarm"):
                out.append({"type": "popup", **trigger(a), "text": a.get("AlarmText"),
                            "duration_s": _num(a.get("PopupTextDuration")),
                            "background_color": colorref(a.get("TextBkgColor"))})
        if (g := self.feature_xml("Triggered Display Measures")):
            for a in g.iter("ClrMeasAlarm"):
                out.append({"type": "display_color", **trigger(a), "colored_channel": a.get("ClrMeasChName"),
                            "color": colorref(a.get("ClrMeasColor"))})
        return out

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
        return {
            "rpm_channel": rpm.get("CHID") if rpm else "",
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
            dlc: dict[str, int | float | str] = {}
            for meta in g.iter("MetaCanale"):
                for c in meta.iter("Canale"):
                    canp = c.child("CANP")
                    if not canp:
                        continue
                    dlc[canp.get("CID")] = _num(canp.get("DLC"))
                    frames.setdefault(canp.get("CID"), []).append({
                        "channel": c.get("LongName"),
                        "start_bit": int(canp.get("sBit") or 0),
                        "bit_length": int(canp.get("bLen") or 0),
                        "flags": canp.get("CFlg"),
                        "enabled": meta.get("Enabled", "1") == "1",
                    })
            out.append({
                "feature": ftype,
                "bitrate": _num(bus.get("bitrate")) if bus else None,
                "termination_120ohm": g.get("R120abil") == "1",
                "frames": [
                    {"id": cid, "dlc": dlc[cid], "signals": sorted(sigs, key=lambda s: s["start_bit"])}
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
                    w["channel"] = ax.get("lnm")
                    w["unit"] = ax.get("UDM")
                texts = [l.get("TEXT") for l in mk.childs("Label") if l.get("TEXT")]
                if texts:
                    w["texts"] = texts
                icons = [i.get("OVERLAY2_ICONA_FEATUREKEY") for i in mk.childs("AiM_Icona") if i.get("OVERLAY2_ICONA_FEATUREKEY")]
                if icons:
                    w["icons"] = icons
                widgets.append(w)
            out.append({"page": pg.get("PAGE_NAME"), "order": _num(pg.get("ORDINE")), "widgets": widgets})
        return out

    def parameters(self) -> dict:
        g = self.feature_xml("ParametersNoRec")
        if not g:
            return {}
        return {k: v for k, v in g.props.items() if k not in ("CONF_NAME", "DATE_TIME")}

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
            "alarms": {f"{a['type']}:{a['trigger']}:{a.get('text') or a.get('led') or a.get('colored_channel')}": a
                       for a in self.alarms()},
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
