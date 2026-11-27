""".cff format: the "compiled" form of each feature that RS3 sends to the dash.

Structure (ASCII text, nestable blocks):

    <hTAGnnnnnnnnnna>   header: 4-character TAG + body length in bytes (10 digits)
    ...body...          key=value| pairs or child blocks
    <TAGcccccc>         footer: sum of the body bytes modulo 65536, in decimal (6 digits)

The length and checksum cover exactly the bytes between the end of the header and the
start of the footer (line breaks included).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

_HEADER = re.compile(rb"<h(.{4})(\d{10})a>")


@dataclass
class Block:
    tag: str
    length: int
    checksum: int
    expected_checksum: int
    fields: dict[str, str] = field(default_factory=dict)
    children: list["Block"] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.checksum == self.expected_checksum

    def to_dict(self) -> dict:
        d: dict = {"tag": self.tag, "length": self.length, "checksum_ok": self.ok}
        if self.fields:
            d["fields"] = self.fields
        if self.children:
            d["children"] = [c.to_dict() for c in self.children]
        return d


def checksum(body: bytes) -> int:
    return sum(body) & 0xFFFF


def _parse_blocks(data: bytes, start: int, end: int) -> list[Block]:
    blocks: list[Block] = []
    pos = start
    while True:
        m = _HEADER.search(data, pos, end)
        if not m:
            break
        tag = m.group(1).decode("ascii", "replace")
        length = int(m.group(2))
        body_start = m.end()
        body_end = body_start + length
        footer = re.compile(rb"<" + re.escape(m.group(1)) + rb"(\d{6})>")
        fm = footer.match(data, body_end)
        expected = int(fm.group(1)) if fm else -1
        body = data[body_start:body_end]
        children = _parse_blocks(data, body_start, body_end)
        fields: dict[str, str] = {}
        if not children:
            for line in body.decode("latin-1").splitlines():
                if "=" in line:
                    k, _, v = line.partition("=")
                    fields[k.strip()] = v.rstrip("|")
        blocks.append(Block(tag, length, checksum(body), expected, fields, children))
        pos = fm.end() if fm else body_end
    return blocks


def parse(data: bytes) -> list[Block]:
    return _parse_blocks(data, 0, len(data))


def build(tag: str, body: bytes) -> bytes:
    """Build a block with a correct header and footer (for the editing phase)."""
    if len(tag) != 4:
        raise ValueError("tag must be 4 characters (pad with spaces)")
    return (
        b"<h" + tag.encode() + b"%010da>" % len(body) + body
        + b"<" + tag.encode() + b"%06d>\r\n" % checksum(body)
    )
