"""Normalized accessibility data models preserving semantic origin."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, Flag, auto
from typing import Any, Dict, List, Optional, Tuple


class SemanticOrigin(str, Enum):
    """Origin of an accessibility property or content reading."""
    UIA = "Windows UI Automation"
    MSAA = "Microsoft Active Accessibility (MSAA)"
    IA2 = "IAccessible2"
    VENDOR_INTEGRATION = "Employer/Vendor Approved Integration"
    USER_PROFILE = "Your local accessibility profile"
    OCR = "Local OCR"
    VISUAL_DESCRIPTION = "Generated Visual Description"
    SHELL_INTEGRATION = "Shell/ConPTY Integration"


REPORT_TABLE_COORDINATES = True  # only validated table cells
SUMMARY_SEPARATOR = ", "  # set from settings.speech_gaps by the runtime


#: State words that differ by keyboard profile, so NVDA and JAWS users hear the words they know. NVDA
#: (controlTypes/state.py) and JAWS both say "unavailable" and "read only"; NVDA says "half checked".
PROFILE_STATE_WORDS = {
    "navigator": {"disabled": "unavailable", "read-only": "read only", "mixed selection": "half checked",
                  "invalid": "invalid entry"},
    "classic": {"disabled": "unavailable", "read-only": "read only"},
}
STATE_WORDS: dict = {}  # set by the runtime from the chosen profile; empty means Kasa's own words


def set_profile_words(profile: str) -> None:
    STATE_WORDS.clear()
    STATE_WORDS.update(PROFILE_STATE_WORDS.get((profile or "").lower(), {}))


def has_position(node) -> bool:
    """A real "3 of 7": both numbers known and at least 1 (Windows uses -1 or 0 for "none")."""
    pos, size = getattr(node, "position_in_set", None), getattr(node, "set_size", None)
    return isinstance(pos, int) and isinstance(size, int) and 0 < pos <= size


def is_spin_field(node: "AccessibleNode") -> bool:
    """A number box (an HTML number input, a spinner with its own text): Windows calls it a spinner and Kasa
    files it with sliders, but you type into it. NVDA and JAWS treat it as an edit field called spin button."""
    return (node is not None and node.role == Role.SLIDER
            and (node.localized_role or "").strip().lower() in ("spin button", "spinner", "spin box"))


#: How a role is spoken when it differs from its name in code. NVDA and JAWS say "radio button" and
#: "combo box", and so does Kasa's own web page reader; focus speech said "radio" and "combobox".
ROLE_WORDS = {"radio": "radio button", "combobox": "combo box"}


def _quiet_roles() -> "frozenset":
    # NVDA's silentRolesOnFocus (controlTypes/role.py): when you move to one of these and it has a name or
    # value, the role adds nothing ("Documents, 3 of 18", not "Documents, list item, 3 of 18"). JAWS does the
    # same for list, menu and tree items. Asking where you are (Kasa+Tab) still says the role.
    return frozenset({Role.LIST_ITEM, Role.MENU_ITEM, Role.TREE_ITEM, Role.CELL, Role.FRAME, Role.APPLICATION,
                      Role.UNKNOWN, Role.TEXT})


class Role(str, Enum):
    APPLICATION = "application"
    WINDOW = "window"
    DIALOG = "dialog"
    BUTTON = "button"
    LINK = "link"
    EDIT = "edit"
    PASSWORD_EDIT = "password"
    CHECKBOX = "checkbox"
    RADIO = "radio"
    COMBOBOX = "combobox"
    LIST = "list"
    LIST_ITEM = "list item"
    TREE = "tree view"
    TREE_ITEM = "tree item"
    TAB = "tab"
    TAB_LIST = "tab list"
    MENU = "menu"
    MENU_ITEM = "menu item"
    TABLE = "table"
    ROW = "row"
    CELL = "cell"
    HEADER = "column header"
    ROW_HEADER = "row header"
    HEADING = "heading"
    LANDMARK = "landmark"
    REGION = "region"
    FRAME = "frame"
    DOCUMENT = "document"
    TEXT = "text"
    SLIDER = "slider"
    PROGRESS = "progress bar"
    ALERT = "alert"
    STATUS = "status"
    TERMINAL = "terminal"
    IMAGE = "image"
    CHART = "chart"
    UNKNOWN = "unknown"


class State(Flag):
    NONE = 0
    FOCUSED = auto()
    DISABLED = auto()
    SELECTED = auto()
    CHECKED = auto()
    MIXED = auto()
    EXPANDED = auto()
    COLLAPSED = auto()
    REQUIRED = auto()
    INVALID = auto()
    READONLY = auto()
    PASSWORD = auto()
    OFFSCREEN = auto()
    MODAL = auto()
    BUSY = auto()
    CHECK_UNKNOWN = auto()  # provider did not expose a usable check state


class CursorKind(str, Enum):
    FOCUS = "keyboard_focus"
    CARET = "text_caret"
    BROWSE = "browse_cursor"
    OBJECT_NAV = "object_navigator"
    MOUSE = "mouse_position"
    BRAILLE_REVIEW = "braille_review"


@dataclass(frozen=True)
class Bounds:
    left: int
    top: int
    width: int
    height: int

    @property
    def center(self) -> Tuple[int, int]:
        return (self.left + self.width // 2, self.top + self.height // 2)

    def contains(self, x: int, y: int) -> bool:
        return (
            self.left <= x < self.left + self.width
            and self.top <= y < self.top + self.height
        )


@dataclass
class TextRange:
    text: str
    start: int = 0
    end: int = 0
    line: int = 1
    column: int = 1
    font_name: Optional[str] = None
    font_size_pt: Optional[float] = None
    bold: bool = False
    italic: bool = False
    underline: bool = False
    indent_spaces: int = 0
    color_fg: Optional[str] = None
    color_bg: Optional[str] = None


@dataclass
class TableCellInfo:
    row: int
    column: int
    row_span: int = 1
    col_span: int = 1
    column_header: Optional[str] = None
    row_header: Optional[str] = None
    is_null: bool = False
    is_empty_string: bool = False


@dataclass
class AccessibleNode:
    """Normalized representation of a UI element across UIA, MSAA, IA2, and integrations."""
    runtime_id: str
    name: str
    role: Role
    app_name: str = ""
    window_title: str = ""
    dialog_title: Optional[str] = None
    value: Optional[str] = None
    description: Optional[str] = None
    states: State = State.NONE
    bounds: Optional[Bounds] = None
    text_range: Optional[TextRange] = None
    table_cell: Optional[TableCellInfo] = None
    heading_level: Optional[int] = None
    landmark_type: Optional[str] = None
    position_in_set: Optional[int] = None
    set_size: Optional[int] = None
    actions: List[str] = field(default_factory=list)
    relationships: Dict[str, List[str]] = field(default_factory=dict)
    parent_id: Optional[str] = None
    children_ids: List[str] = field(default_factory=list)
    origin: SemanticOrigin = SemanticOrigin.UIA
    property_origins: Dict[str, SemanticOrigin] = field(default_factory=dict)
    validation_message: Optional[str] = None
    is_protected: bool = False
    confidence: float = 1.0  # 1.0 for native semantics; <1.0 for OCR/visual inference
    shortcut: Optional[str] = None        # accelerator (Ctrl+S) or access key (Alt+F)
    tree_level: Optional[int] = None      # depth in a tree view (level 1 = top)
    item_status: Optional[str] = None     # e.g. "Busy", "Unread", "3 new messages"
    localized_role: Optional[str] = None  # the app's own role word, used when Kasa doesn't know the role
    class_name: str = ""
    framework_id: str = ""
    automation_id: str = ""

    def label_key(self) -> str:
        """Stable identity for a user-approved label (survives restarts better than runtime ids)."""
        if self.automation_id:
            return f"{self.role.value}|{self.class_name}|{self.automation_id}"
        pos = f"{self.position_in_set}/{self.set_size}" if has_position(self) else ""
        return f"{self.role.value}|{self.class_name}|{self.window_title}|{pos}"

    def is_enabled(self) -> bool:
        return not (self.states & State.DISABLED)

    def get_property_origin(self, prop_name: str) -> SemanticOrigin:
        return self.property_origins.get(prop_name, self.origin)

    def check_state_word(self) -> Optional[str]:
        """One authoritative check/selection label for focus, browse and state-change speech."""
        if self.role not in (Role.CHECKBOX, Role.RADIO):
            return None
        if self.states & State.CHECK_UNKNOWN:
            return "check state unavailable"
        if self.states & State.CHECKED or (self.role == Role.RADIO and self.states & State.SELECTED):
            return "checked"
        if self.role == Role.CHECKBOX and self.states & State.MIXED:
            return "mixed selection"
        return "not checked"

    def describe_states(self, focus: bool = False) -> List[str]:
        labels: List[str] = []
        if self.states & State.DISABLED:
            labels.append("disabled")
        check_word = self.check_state_word()
        if check_word is not None:
            labels.append(check_word)
        else:
            # A desktop icon or a list/tree item you land on is selected just by being focused, so JAWS and
            # NVDA do not say "selected" there (owner feedback, 24 December: "PowerISO, selected" on every
            # icon). Kasa says it only when it is not implied by focus, as on a selected tab or when the
            # selection actually changes (focus is False then).
            if self.states & State.SELECTED and not (focus and self.role in _quiet_roles()):
                labels.append("selected")
            if self.states & State.CHECKED:
                labels.append("pressed" if self.role == Role.BUTTON else "checked")
            # MIXED on ordinary list items, desktop icons or unrelated controls is not a checkbox.
        if self.states & State.EXPANDED:
            labels.append("expanded")
        elif self.states & State.COLLAPSED:
            labels.append("collapsed")
        if self.states & State.REQUIRED:
            labels.append("required")
        if self.states & State.INVALID:
            labels.append("invalid")
        if self.states & State.READONLY:
            labels.append("read-only")
        if self.states & State.PASSWORD or self.is_protected:
            labels.append("protected input")
        if self.states & State.MODAL:
            labels.append("modal")
        return [STATE_WORDS.get(label, label) for label in labels]

    def to_summary(self, include_origin: bool = False, focus: bool = False) -> str:
        """What Kasa says for this item. focus=True is for moving to it: like NVDA, roles that add nothing
        once the item has a name (list item, menu item, tree item, cell...) are left out."""
        parts: List[str] = []
        display_name = "[Protected]" if (self.is_protected or self.states & State.PASSWORD) else self.name
        if display_name:
            parts.append(display_name)
        # NVDA's silentValuesForRoles: a link's value is its address, and check boxes, radio buttons and menu
        # items carry their state elsewhere, so their value is never read (16 December: every link in Kasa
        # Browser carried about 90 letters of address). The link destination key still says where it goes.
        value_ok = (self.value is not None and self.role not in (Role.LINK, Role.CHECKBOX, Role.RADIO, Role.MENU_ITEM)
                    and not (self.is_protected or self.states & State.PASSWORD)
                    and self.value != display_name and self.value != "")
        quiet_role = focus and self.role in _quiet_roles() and bool(display_name or value_ok)
        if self.role == Role.HEADING and self.heading_level:
            parts.append(f"heading level {self.heading_level}")
        elif self.role == Role.UNKNOWN and self.localized_role:
            parts.append(self.localized_role)  # the program's own role words, as NVDA's roleText, are kept
        elif self.role not in (Role.UNKNOWN, Role.TEXT) and not quiet_role:
            parts.append("spin button" if is_spin_field(self) else ROLE_WORDS.get(self.role.value, self.role.value))
        if value_ok:
            parts.append(str(self.value))
        state_strs = self.describe_states(focus=focus)
        if state_strs:
            parts.append(" ".join(state_strs))
        if has_position(self):
            parts.append(f"{self.position_in_set} of {self.set_size}")
        if self.tree_level and self.role == Role.TREE_ITEM:
            parts.append(f"level {self.tree_level}")
        if self.item_status:
            parts.append(self.item_status)
        if REPORT_TABLE_COORDINATES and self.table_cell and self.role not in (Role.LIST_ITEM, Role.TREE_ITEM):
            # Icons on the desktop and in Explorer's icon views are laid out in a grid; their row and column
            # mean nothing (NVDA does not read them). Real table cells keep them.
            tc = self.table_cell
            cell_pos = f"row {tc.row} column {tc.column}"
            if tc.column_header:
                cell_pos = f"{tc.column_header} {cell_pos}"
            parts.append(cell_pos)
        if self.validation_message:
            parts.append(f"validation: {self.validation_message}")
        if self.shortcut and not (self.is_protected or self.states & State.PASSWORD):
            parts.append(self.shortcut)
        if include_origin and self.origin in (SemanticOrigin.OCR, SemanticOrigin.VISUAL_DESCRIPTION):
            parts.append(f"(source: {self.origin.value})")
        # A short pause between the name and the rest, like NVDA ("Recycle Bin, list item, 1 of 5"), so the
        # name stands apart from the information. SUMMARY_SEPARATOR = " " gives the old run-together speech.
        return SUMMARY_SEPARATOR.join(p for p in parts if p)
