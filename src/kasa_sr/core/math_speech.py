"""Speaking equations on web pages (MathML), from the structure the browser exposes.

Chrome, Edge and Firefox expose each MathML part (fraction, power, root, row) as an object with a role, and the
numbers, letters and signs as named objects inside. Kasa reads that tree in words, the way NVDA's MathCAT reads
simple equations: "fraction, x plus 1 over 2, end fraction", "x squared", "square root of 2".
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

SIGNS = {"+": "plus", "-": "minus", "\u2212": "minus", "=": "equals", "\u00d7": "times", "*": "times",
         "\u00b7": "times", "/": "divided by", "\u00f7": "divided by", "<": "is less than", ">": "is greater than",
         "\u2264": "is less than or equal to", "\u2265": "is greater than or equal to", "\u2260": "is not equal to",
         "\u00b1": "plus or minus", "(": "open bracket", ")": "close bracket", "\u221e": "infinity",
         "\u03c0": "pi", "\u2211": "sum", "\u222b": "integral", "\u03b8": "theta", "\u03b1": "alpha", "\u03b2": "beta"}


@dataclass
class MathNode:
    role: str                     # "math", "fraction", "superscript", "subscript", "square root", "root", "row"...
    name: str = ""
    children: List["MathNode"] = field(default_factory=list)
    incomplete: bool = False


def kind_of(role: str) -> str:
    r = (role or "").lower().replace("mathml", "").replace("_", " ").strip()
    if "frac" in r:
        return "fraction"
    if "subsup" in r or "sub sup" in r:
        return "subsup"
    if "sup" in r or "superscript" in r:
        return "superscript"
    if "sub" in r:
        return "subscript"
    if "sqrt" in r or "square root" in r:
        return "sqrt"
    if "root" in r:
        return "root"
    return "row"


def _leaf(name: str) -> str:
    name = (name or "").strip()
    return SIGNS.get(name, name)


def _power(exp: str) -> str:
    return {"2": "squared", "3": "cubed"}.get(exp, f"to the power {exp}")


def speak(node: MathNode, depth: int = 0) -> str:
    if depth > 30:
        return ""
    parts = [speak(c, depth + 1) for c in node.children]
    parts = [p for p in parts if p]
    kind = kind_of(node.role)
    if not node.children:
        return _leaf(node.name)
    if kind == "fraction" and len(parts) >= 2:
        return f"fraction, {parts[0]} over {parts[1]}, end fraction"
    if kind == "superscript" and len(parts) >= 2:
        return f"{parts[0]} {_power(parts[1])}"
    if kind == "subscript" and len(parts) >= 2:
        return f"{parts[0]} sub {parts[1]}"
    if kind == "subsup" and len(parts) >= 3:
        return f"{parts[0]} sub {parts[1]} {_power(parts[2])}"
    if kind == "sqrt":
        return f"square root of {' '.join(parts)}"
    if kind == "root" and len(parts) >= 2:
        return f"root {parts[1]} of {parts[0]}"
    return " ".join(parts)


def equation_words(node: MathNode) -> str:
    words = speak(node).strip()
    return f"math, {words}" if words else "math"


class MathReview:
    """Local read-only navigation of the exact exposed mathematical structure."""

    def __init__(self, root: MathNode):
        self.root = root
        self.path: list[int] = []

    def _at(self, path):
        node = self.root
        for index in path:
            node = node.children[index]
        return node

    def current(self):
        node = self._at(self.path)
        words = speak(node) or "unlabelled math part"
        if not self.path:
            return "Equation. " + words + (". Partial structure." if self.root.incomplete else "")
        parent = self._at(self.path[:-1])
        index = self.path[-1]
        labels = {"fraction": ("numerator", "denominator"), "superscript": ("base", "exponent"),
                  "subscript": ("base", "subscript"), "subsup": ("base", "subscript", "exponent"),
                  "root": ("radicand", "root index")}
        parts = labels.get(kind_of(parent.role), ())
        label = parts[index] if index < len(parts) else f"Part {index + 1} of {len(parent.children)}"
        return f"{label}. {words}"

    def key(self, key: str) -> tuple[str, bool]:
        if key == "escape":
            return "Equation review closed.", True
        if key in ("space", "enter"):
            return self.current(), False
        if key == "up":
            if not self.path:
                return "Top of equation. " + self.current(), False
            self.path.pop()
        elif key == "down" or (len(key) == 1 and key in "123456789"):
            index = 0 if key == "down" else int(key) - 1
            children = self._at(self.path).children
            if index >= len(children):
                return "No such part inside this mathematical expression.", False
            self.path.append(index)
        elif key in ("left", "right", "home", "end"):
            if not self.path:
                return "At equation root. Down enters its parts.", False
            siblings = self._at(self.path[:-1]).children
            index = {"left": self.path[-1] - 1, "right": self.path[-1] + 1,
                     "home": 0, "end": len(siblings) - 1}[key]
            if not 0 <= index < len(siblings):
                return "First part." if index < 0 else "Last part.", False
            self.path[-1] = index
        else:
            return "", False
        return self.current(), False
