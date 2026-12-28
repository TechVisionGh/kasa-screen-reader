"""JAWS touch cursor element types (Page Up and Page Down choose, Left and Right move by that type)."""
from typing import Optional, Tuple

#: (name, UIA control type ids). None means every object.
TYPES: Tuple[Tuple[str, Optional[frozenset]], ...] = (
    ("Objects", None),
    ("Buttons", frozenset({50000, 50031})),
    ("Links", frozenset({50005})),
    ("Edit fields", frozenset({50004, 50003})),
    ("Check boxes and radio buttons", frozenset({50002, 50013})),
    ("List items", frozenset({50007, 50024, 50029})),
    ("Tabs", frozenset({50019})),
    ("Menu items", frozenset({50011})),
    ("Images", frozenset({50006})),
    ("Text", frozenset({50020})),
)


def cycle(index: int, forward: bool) -> int:
    return (index + (1 if forward else -1)) % len(TYPES)


def matches(index: int, control_type: Optional[int]) -> bool:
    wanted = TYPES[index % len(TYPES)][1]
    return wanted is None or control_type in wanted
