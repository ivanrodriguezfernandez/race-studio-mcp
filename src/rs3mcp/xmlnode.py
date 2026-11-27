"""Generic model of Race Studio 3 XML files.

All RS3 XML files follow the same pattern:

    <e c="Class" i="id">          -> element (node)
      <p n="Property">value</p>   -> property
      <e c="Child" ...> ... </e>
    </e>
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Iterator


@dataclass
class Node:
    cls: str
    id: str = ""
    props: dict[str, str] = field(default_factory=dict)
    children: list["Node"] = field(default_factory=list)

    def get(self, name: str, default: str = "") -> str:
        return self.props.get(name, default)

    def child(self, cls: str) -> "Node | None":
        return next((c for c in self.children if c.cls == cls), None)

    def childs(self, cls: str) -> list["Node"]:
        return [c for c in self.children if c.cls == cls]

    def iter(self, cls: str | None = None) -> Iterator["Node"]:
        """Depth-first walk over all descendants (including self)."""
        if cls is None or self.cls == cls:
            yield self
        for c in self.children:
            yield from c.iter(cls)

    def find(self, cls: str) -> "Node | None":
        return next((n for n in self.iter(cls) if n is not self), None)

    def to_dict(self, depth: int = -1) -> dict:
        d: dict = {"class": self.cls, **self.props}
        if self.children and depth != 0:
            d["children"] = [c.to_dict(depth - 1) for c in self.children]
        return d


def _convert(el: ET.Element) -> Node:
    node = Node(cls=el.get("c", el.tag), id=el.get("i", ""))
    for ch in el:
        if ch.tag == "p":
            node.props[ch.get("n", "")] = ch.text or ""
        else:
            node.children.append(_convert(ch))
    return node


def parse(data: bytes) -> Node:
    """Convert an RS3 XML document into a Node tree. The root keeps its tag as its class."""
    return _convert(ET.fromstring(data))
