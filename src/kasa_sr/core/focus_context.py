"""Say the groups focus moves into, like NVDA's focusEntered and TalkBack's "in list".

When focus moves, NVDA announces each container it newly entered, outermost first ("Payment details grouping,
Card number edit"), and never announces leaving one. Kasa does the same for the containers that help you know
where you are: dialogs, named groups, lists, tables, trees, toolbars and tab panels. Windows themselves are
announced separately (the window title), so they are skipped here.

Plain logic: the Windows side only supplies the chain of containers above the focused control.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import List, Optional, Sequence

# UI Automation control types worth naming when focus enters them.
GROUP, LIST, DATAGRID, TABLE, TREE, TOOLBAR, TAB, WINDOW, MENU = (
    50026, 50008, 50028, 50036, 50023, 50021, 50018, 50032, 50009)
ROLE_WORDS = {GROUP: "grouping", LIST: "list", DATAGRID: "table", TABLE: "table", TREE: "tree view",
              TOOLBAR: "tool bar", TAB: "tab control", WINDOW: "dialog"}
NEEDS_NAME = {GROUP, TOOLBAR, TAB}  # unnamed layout groups are noise: NVDA skips them too
DIALOG_CLASSES = {"#32770"}


def is_task_switcher_label(text: str) -> bool:
    return " ".join((text or "").casefold().strip(" .,:;!").split()) in {
        "task switching", "task switcher", "running application", "running applications",
    }


def task_switcher_item_name(node) -> Optional[str]:
    """Return a concise window name for a task-switcher entry, or None outside the switcher."""
    title_is_switcher = is_task_switcher_label(node.window_title)
    shell_class = (node.class_name or "").casefold() in {"taskswitcherwnd", "multitaskingviewframe"}
    role_is_switcher = is_task_switcher_label(node.localized_role)
    if not (title_is_switcher or shell_class or role_is_switcher or is_task_switcher_label(node.name)):
        return None
    for value in (node.name, node.value):
        if isinstance(value, str) and value.strip() and not is_task_switcher_label(value):
            name, separator, description = value.strip().rpartition(",")
            return name.strip() if separator and is_task_switcher_label(description) else value.strip()
    return ""


@dataclass(frozen=True)
class Container:
    key: str            # stable identity while the program runs (UI Automation runtime id)
    control_type: int
    name: str = ""
    class_name: str = ""
    item_count: Optional[int] = None  # lists and tables: how many items, when known
    is_dialog: bool = False

    def worth_saying(self, window_title: str = "", focus_name: str = "") -> bool:
        if is_task_switcher_label(self.name):
            return False
        ct = self.control_type
        if ct == WINDOW:  # only dialogs inside the window (the window title is said separately)
            if not (self.is_dialog or self.class_name in DIALOG_CLASSES):
                return False
            return bool(self.name) and self.name != window_title
        if ct not in ROLE_WORDS:
            return False
        name = (self.name or "").strip()
        if ct in NEEDS_NAME and not name:
            return False
        if name and (name == focus_name or len(name) > 120):
            return False  # the item says it anyway; or a container named with all its text
        return True

    def speech(self) -> str:
        role = ROLE_WORDS.get(self.control_type, "")
        name = " ".join((self.name or "").split())
        text = f"{name} {role}".strip()
        if self.control_type in (LIST, DATAGRID, TABLE, TREE) and self.item_count:
            text += f", {self.item_count} items"
        return text


def entered(previous: Sequence[Container], current: Sequence[Container]) -> List[Container]:
    """The containers in ``current`` (outermost first) that focus was not already inside."""
    same = 0
    for a, b in zip(previous, current):
        if a.key != b.key:
            break
        same += 1
    return list(current[same:])


def announce(previous: Sequence[Container], current: Sequence[Container], window_title: str = "",
             focus_name: str = "") -> str:
    """What to say before the focused item, or '' (moving inside the same groups says nothing extra)."""
    words = [c.speech() for c in entered(previous, current) if c.worth_saying(window_title, focus_name)]
    return ", ".join(w for w in words if w)


_STATE_CLASS = re.compile(r"focus|hover|(^|[-_:])active($|[-_:])", re.IGNORECASE)


def stable_class(class_name: str) -> str:
    """A web element's class without the ones a page adds only while it has focus or the mouse ("ProseMirror"
    becomes "ProseMirror ProseMirror-focused" a moment after focus arrives). Otherwise the same message box
    counted as a new focus and was read twice after Alt+Tab (22 December)."""
    words = (class_name or "").split()
    return " ".join(w for w in words if not _STATE_CLASS.search(w))
