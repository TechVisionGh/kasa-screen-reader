"""Windows UI Automation, MSAA/IAccessible, IAccessible2, and UAC/Secure Desktop adapter.

All platform data flows through ``normalize_from_raw`` so that the same
normalisation is exercised by the Linux test-suite and by the live Windows
runtime. Live UIA reading lives in ``UIAReader``; it must be created on the
thread that uses it (COM apartment rules).
"""

from __future__ import annotations

import platform
import sys
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from ..core.models import AccessibleNode, Bounds, Role, SemanticOrigin, State, TableCellInfo

# --- UIA ControlType IDs (UIAutomationClient.h, UIA_*ControlTypeId) ----------
UIA_CONTROL_TYPE_MAP: Dict[int, Role] = {
    50000: Role.BUTTON,       # Button
    50001: Role.TABLE,        # Calendar (grid of days)
    50002: Role.CHECKBOX,     # CheckBox
    50003: Role.COMBOBOX,     # ComboBox
    50004: Role.EDIT,         # Edit
    50005: Role.LINK,         # Hyperlink
    50006: Role.IMAGE,        # Image
    50007: Role.LIST_ITEM,    # ListItem
    50008: Role.LIST,         # List
    50009: Role.MENU,         # Menu
    50010: Role.MENU,         # MenuBar
    50011: Role.MENU_ITEM,    # MenuItem
    50012: Role.PROGRESS,     # ProgressBar
    50013: Role.RADIO,        # RadioButton
    50015: Role.SLIDER,       # Slider
    50016: Role.SLIDER,       # Spinner
    50017: Role.STATUS,       # StatusBar
    50018: Role.TAB_LIST,     # Tab (the container)
    50019: Role.TAB,          # TabItem
    50020: Role.TEXT,         # Text
    50023: Role.TREE,         # Tree
    50024: Role.TREE_ITEM,    # TreeItem
    50026: Role.REGION,       # Group
    50028: Role.TABLE,        # DataGrid
    50029: Role.ROW,          # DataItem
    50030: Role.DOCUMENT,     # Document
    50031: Role.BUTTON,       # SplitButton
    50032: Role.WINDOW,       # Window
    50033: Role.REGION,       # Pane
    50035: Role.HEADER,       # HeaderItem
    50036: Role.TABLE,        # Table
    # 50037 is TitleBar, NOT dialog. Dialogs are detected via UIA_IsDialogPropertyId.
}

# --- MSAA ROLE_SYSTEM_* constants (oleacc.h) ----------------------------------
MSAA_ROLE_MAP: Dict[int, Role] = {
    0x08: Role.ALERT,         # ROLE_SYSTEM_ALERT
    0x09: Role.WINDOW,        # ROLE_SYSTEM_WINDOW
    0x0A: Role.REGION,        # ROLE_SYSTEM_CLIENT
    0x0B: Role.MENU,          # ROLE_SYSTEM_MENUPOPUP
    0x0C: Role.MENU_ITEM,     # ROLE_SYSTEM_MENUITEM
    0x0E: Role.APPLICATION,   # ROLE_SYSTEM_APPLICATION
    0x0F: Role.DOCUMENT,      # ROLE_SYSTEM_DOCUMENT
    0x10: Role.REGION,        # ROLE_SYSTEM_PANE
    0x11: Role.CHART,         # ROLE_SYSTEM_CHART
    0x12: Role.DIALOG,        # ROLE_SYSTEM_DIALOG
    0x14: Role.REGION,        # ROLE_SYSTEM_GROUPING
    0x17: Role.STATUS,        # ROLE_SYSTEM_STATUSBAR
    0x18: Role.TABLE,         # ROLE_SYSTEM_TABLE
    0x19: Role.HEADER,        # ROLE_SYSTEM_COLUMNHEADER
    0x1A: Role.ROW_HEADER,    # ROLE_SYSTEM_ROWHEADER
    0x1C: Role.ROW,           # ROLE_SYSTEM_ROW
    0x1D: Role.CELL,          # ROLE_SYSTEM_CELL
    0x1E: Role.LINK,          # ROLE_SYSTEM_LINK
    0x21: Role.LIST,          # ROLE_SYSTEM_LIST
    0x22: Role.LIST_ITEM,     # ROLE_SYSTEM_LISTITEM
    0x23: Role.TREE,          # ROLE_SYSTEM_OUTLINE
    0x24: Role.TREE_ITEM,     # ROLE_SYSTEM_OUTLINEITEM
    0x25: Role.TAB,           # ROLE_SYSTEM_PAGETAB
    0x28: Role.IMAGE,         # ROLE_SYSTEM_GRAPHIC
    0x29: Role.TEXT,          # ROLE_SYSTEM_STATICTEXT
    0x2A: Role.EDIT,          # ROLE_SYSTEM_TEXT (editable text)
    0x2B: Role.BUTTON,        # ROLE_SYSTEM_PUSHBUTTON
    0x2C: Role.CHECKBOX,      # ROLE_SYSTEM_CHECKBUTTON
    0x2D: Role.RADIO,         # ROLE_SYSTEM_RADIOBUTTON
    0x2E: Role.COMBOBOX,      # ROLE_SYSTEM_COMBOBOX
    0x30: Role.PROGRESS,      # ROLE_SYSTEM_PROGRESSBAR
    0x33: Role.SLIDER,        # ROLE_SYSTEM_SLIDER
    0x34: Role.SLIDER,        # ROLE_SYSTEM_SPINBUTTON
    0x38: Role.BUTTON,        # ROLE_SYSTEM_BUTTONDROPDOWN
    0x3C: Role.TAB_LIST,      # ROLE_SYSTEM_PAGETABLIST
    0x3E: Role.BUTTON,        # ROLE_SYSTEM_SPLITBUTTON
}

# --- UIA property IDs used by the live reader ---------------------------------
UIA_VALUE_VALUE = 30045
UIA_VALUE_IS_READONLY = 30046
UIA_RANGE_VALUE = 30047
UIA_RANGE_MINIMUM = 30049
UIA_RANGE_MAXIMUM = 30050
UIA_TOGGLE_STATE = 30086
UIA_LEGACY_NAME = 30092
UIA_LEGACY_ROLE = 30095
UIA_LEGACY_STATE = 30096
UIA_EXPAND_COLLAPSE_STATE = 30070
UIA_SELECTION_ITEM_IS_SELECTED = 30079
UIA_IS_REQUIRED_FOR_FORM = 30025
UIA_IS_GRID_ITEM_PATTERN_AVAILABLE = 30029
UIA_IS_INVOKE_PATTERN_AVAILABLE = 30031
UIA_IS_ANNOTATION_PATTERN_AVAILABLE = 30118
UIA_GRID_ITEM_ROW = 30064
UIA_GRID_ITEM_COLUMN = 30065
UIA_POSITION_IN_SET = 30152
UIA_SIZE_OF_SET = 30153
UIA_HEADING_LEVEL = 30173
UIA_IS_DIALOG = 30174
UIA_ITEM_STATUS = 30026
UIA_ACCELERATOR_KEY = 30006
UIA_ACCESS_KEY = 30007
UIA_LEVEL = 30154
UIA_LOCALIZED_CONTROL_TYPE = 30004
UIA_CLASS_NAME = 30012
UIA_FRAMEWORK_ID = 30024
UIA_ARIA_ROLE = 30101
UIA_ARIA_PROPERTIES = 30102            # "haspopup=menu;invalid=spelling;..."

def line_and_column(text_before: str) -> str:
    """'Line 3, column 5' for the text from the start of a document up to the caret."""
    text = (text_before or "").replace("\r\n", "\n").replace("\r", "\n")
    line = text.count("\n") + 1
    column = len(text) - (text.rfind("\n") + 1) + 1
    return f"Line {line}, column {column}"


# Page containers found by their ARIA role, for browse mode's quick keys (Q block quote, O article or embedded...).
_START_ROLES = {"article": "article", "blockquote": "block quote", "paragraph": "paragraph", "main": "main",
                "application": "embedded object", "dialog": "embedded object", "alertdialog": "embedded object",
                "video": "embedded object", "audio": "embedded object", "embed": "embedded object",
                "tablist": "tab control", "iframe": "frame"}
UIA_TABLE_ITEM_PATTERN = 10013
UIA_GRID_ITEM_PATTERN = 10007


@dataclass
class SecurityBoundaryStatus:
    is_windows: bool
    is_elevated: bool
    has_ui_access: bool
    secure_desktop_active: bool
    note: str


class WindowsAccessibilityAdapter:
    """
    Unified normalisation for Windows UIA, MSAA/IAccessible, and IAccessible2.
    On non-Windows hosts it still normalises raw property dictionaries (used by tests).
    """

    def __init__(self) -> None:
        self.is_windows = sys.platform == "win32"
        self.arch = platform.machine() or "AMD64"

    # ------------------------------------------------------------------ security
    def check_security_boundary(self) -> SecurityBoundaryStatus:
        """Report elevation, uiAccess and Secure Desktop status. Never bypasses Windows access controls."""
        if not self.is_windows:
            return SecurityBoundaryStatus(
                False, False, False, False,
                "Running on non-Windows host (simulation mode). Windows UAC/Secure Desktop checks require Windows 10/11.",
            )
        try:
            import ctypes
            from ctypes import wintypes

            advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            kernel32.GetCurrentProcess.restype = wintypes.HANDLE
            advapi32.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
            advapi32.GetTokenInformation.argtypes = [
                wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)
            ]
            TOKEN_QUERY, TOKEN_ELEVATION, TOKEN_UIACCESS = 0x0008, 20, 26

            token = wintypes.HANDLE()
            elevated = ui_access = False
            if advapi32.OpenProcessToken(kernel32.GetCurrentProcess(), TOKEN_QUERY, ctypes.byref(token)):
                val, ret = wintypes.DWORD(), wintypes.DWORD()
                if advapi32.GetTokenInformation(token, TOKEN_ELEVATION, ctypes.byref(val), 4, ctypes.byref(ret)):
                    elevated = bool(val.value)
                val = wintypes.DWORD()
                if advapi32.GetTokenInformation(token, TOKEN_UIACCESS, ctypes.byref(val), 4, ctypes.byref(ret)):
                    ui_access = bool(val.value)
                kernel32.CloseHandle(token)

            user32.OpenInputDesktop.restype = wintypes.HANDLE
            hdesk = user32.OpenInputDesktop(0, False, 0x0001)
            secure = not hdesk  # access to input desktop denied => Winlogon/Secure Desktop likely active
            if hdesk:
                user32.CloseDesktop(hdesk)
            note = (
                "uiAccess active: elevated windows and UAC prompts are readable."
                if ui_access else
                "uiAccess not active: elevated (admin) windows and UAC prompts cannot be read. "
                "Requires a signed build with uiAccess=true installed under Program Files."
            )
            return SecurityBoundaryStatus(True, elevated, ui_access, secure, note)
        except Exception as exc:  # pragma: no cover - Windows only
            return SecurityBoundaryStatus(True, False, False, False, f"Security boundary check fallback: {exc}")

    # ------------------------------------------------------------- normalisation
    def normalize_from_raw(
        self,
        raw: Dict[str, Any],
        origin: SemanticOrigin = SemanticOrigin.UIA,
    ) -> AccessibleNode:
        """Normalise a raw UIA/MSAA/IA2 property dictionary into an AccessibleNode preserving property origins."""
        if origin == SemanticOrigin.UIA and "control_type_id" in raw:
            role = UIA_CONTROL_TYPE_MAP.get(int(raw["control_type_id"]), Role.UNKNOWN)
        elif origin in (SemanticOrigin.MSAA, SemanticOrigin.IA2) and "msaa_role_id" in raw:
            role = MSAA_ROLE_MAP.get(int(raw["msaa_role_id"]), Role.UNKNOWN)
        else:
            role = Role(raw["role"]) if raw.get("role") in {r.value for r in Role} else Role.UNKNOWN
        if raw.get("is_dialog"):
            role = Role.DIALOG
        if raw.get("is_password") and role == Role.EDIT:
            role = Role.PASSWORD_EDIT

        flag_map = {
            "disabled": State.DISABLED, "selected": State.SELECTED, "checked": State.CHECKED,
            "mixed": State.MIXED, "check_unknown": State.CHECK_UNKNOWN,
            "expanded": State.EXPANDED, "collapsed": State.COLLAPSED,
            "required": State.REQUIRED, "invalid": State.INVALID, "readonly": State.READONLY,
            "is_password": State.PASSWORD, "focused": State.FOCUSED,
        }
        states = State.NONE
        for key, flag in flag_map.items():
            if raw.get(key):
                states |= flag

        bounds = None
        if all(k in raw for k in ("left", "top", "width", "height")):
            bounds = Bounds(int(raw["left"]), int(raw["top"]), int(raw["width"]), int(raw["height"]))

        table_cell = None
        if (type(raw.get("grid_row")) is int and type(raw.get("grid_column")) is int
                and raw["grid_row"] >= 0 and raw["grid_column"] >= 0
                and raw.get("grid_is_table") is True):
            table_cell = TableCellInfo(
                row=int(raw["grid_row"]) + 1, column=int(raw["grid_column"]) + 1,
                column_header=raw.get("column_header"), row_header=raw.get("row_header"),
            )

        prop_origins = {
            prop: origin
            for prop in ("name", "role", "value", "states", "bounds")
            if prop in raw or prop in ("role", "states")
        }

        return AccessibleNode(
            runtime_id=str(raw.get("runtime_id", "node-0")),
            name=str(raw.get("name", "") or ""),
            role=role,
            app_name=str(raw.get("app_name", "") or ""),
            window_title=str(raw.get("window_title", "") or ""),
            dialog_title=raw.get("dialog_title"),
            value=raw.get("value"),
            description=raw.get("description") or None,
            states=states,
            bounds=bounds,
            table_cell=table_cell,
            heading_level=raw.get("heading_level"),
            position_in_set=raw.get("position_in_set"),
            set_size=raw.get("set_size"),
            actions=list(raw.get("actions", [])),
            origin=origin,
            property_origins=prop_origins,
            is_protected=bool(raw.get("is_password", False)),
            shortcut=_format_shortcut(raw.get("accelerator_key"), raw.get("access_key")),
            tree_level=raw.get("tree_level"),
            item_status=(raw.get("item_status") or None),
            localized_role=(raw.get("localized_role") or None),
            class_name=str(raw.get("class_name", "") or ""),
            framework_id=str(raw.get("framework_id", "") or ""),
            automation_id=str(raw.get("automation_id", "") or ""),
        )


def _format_shortcut(accelerator: Optional[str], access_key: Optional[str]) -> Optional[str]:
    """'Ctrl+S' and/or 'Alt+F'. A bare access key letter becomes 'Alt+<letter>' only on menu bars;
    elsewhere it is spoken as the letter to press while the menu is open."""
    parts = []
    for key in (access_key, accelerator):
        key = (key or "").strip()
        if key and key not in parts:
            parts.append(key)
    if not parts:
        return None
    return " ".join(p.replace("Ctrl+", "Control ").replace("Shift+", "Shift ").replace("Alt+", "Alt ")
                    .replace("+", " ") for p in parts)


def _clean_variant(value: Any, expected: tuple) -> Any:
    """UIA returns a 'not supported' COM sentinel for missing properties; keep only plain values."""
    # bool is a subclass of int in Python, but is not a UIA enum or numeric state.
    if isinstance(value, bool) and bool not in expected:
        return None
    return value if isinstance(value, expected) else None


def _state_property(el: Any, cached: bool, pid: int, expected: tuple) -> Any:
    """Use ignoreDefaultValue=True: unsupported UIA enums otherwise look like real zero states."""
    prefix = "GetCachedPropertyValue" if cached else "GetCurrentPropertyValue"
    try:
        read = getattr(el, prefix + "Ex", None)
        value = read(pid, True) if read is not None else getattr(el, prefix)(pid)
        return _clean_variant(value, expected)
    except Exception:
        return None


def range_value_text(value, minimum, maximum, *, progress=False) -> Optional[str]:
    """Use RangeValue for native sliders/progress controls without ValuePattern."""
    import math
    if type(value) not in (int, float) or not math.isfinite(value):
        return None
    if progress:
        if (type(minimum) not in (int, float) or type(maximum) not in (int, float)
                or not math.isfinite(minimum) or not math.isfinite(maximum)
                or not minimum <= value <= maximum or minimum >= maximum):
            return None
        return f"{100 * (value - minimum) / (maximum - minimum):.0f}%"
    return f"{value:g}"


def _check_flags(role: Role, toggle: Any, selection: Any, legacy: Any) -> Dict[str, bool]:
    """UIA Toggle is authoritative for checkboxes; radios normally use SelectionItem.
    Fallback to actual MSAA check bits only for checkable controls.
    """
    if role == Role.RADIO and isinstance(selection, bool):
        return {"checked": selection}
    if type(toggle) is int and toggle in (0, 1, 2):
        if toggle != 2 or role != Role.RADIO:
            return {"checked": toggle == 1, "mixed": toggle == 2}
    if role in (Role.CHECKBOX, Role.RADIO):
        if type(legacy) is int:
            if role == Role.CHECKBOX and legacy & 0x20:  # STATE_SYSTEM_MIXED
                return {"mixed": True}
            return {"checked": bool(legacy & 0x10)}  # STATE_SYSTEM_CHECKED
        return {"check_unknown": True}
    return {}


# Native installers (including NSIS and Inno Setup) use Win32/VCL button
# windows. Some UIA proxies expose them as plain text/custom controls, or
# label a check box as a push button. The LegacyIAccessible role is genuine
# provider metadata; don't infer anything from the words "Launch" or "Finish".
_NATIVE_BUTTON_CLASSES = frozenset({
    "button", "tbutton", "tcheckbox", "tradiobutton", "tbitbtn",
    "tnewbutton", "tnewcheckbox", "tnewradiobutton",
})
_LEGACY_BUTTON_TYPES = {0x2B: 50000, 0x2C: 50002, 0x2D: 50013}


def _is_native_button(class_name: str, framework: str) -> bool:
    return (framework or "").casefold() in ("", "win32") and (class_name or "").casefold() in _NATIVE_BUTTON_CLASSES


def _native_button_type(control_type: int, legacy_role: Any) -> int:
    legacy_type = _LEGACY_BUTTON_TYPES.get(legacy_role) if type(legacy_role) is int else None
    if legacy_type is not None:
        if control_type in (0, 50020, 50025, 50026, 50033):
            return legacy_type
        if control_type == 50000 and legacy_type in (50002, 50013):
            return legacy_type
    return control_type  # retain specific, valid UIA semantics


import re as _re
_ENDS_READ_MORE = _re.compile(r"(?:read|see|show)\s+more\s*[.…›>]*\s*$", _re.IGNORECASE)


def _tail_kind(el) -> bool:
    """A part whose own text ends in Read more. Buttons, links and text, and (0.57.9, owner's log 28 December: a
    message said Read more but no button was found in 388 parts) the group or span WhatsApp now draws it in. Only
    tried with Invoke or the default action, never a click."""
    try:
        return int(el.CurrentControlType) in (50000, 50005, 50020, 50026, 50033, 50030)
    except Exception:
        return False


class UIAReader:  # pragma: no cover - requires Windows + comtypes
    """Live UI Automation reader. Create and use on a single COM-initialised thread."""

    def __init__(self) -> None:
        import comtypes  # type: ignore
        import comtypes.client  # type: ignore

        try:
            comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        except OSError:
            pass  # thread already initialised
        comtypes.client.GetModule("UIAutomationCore.dll")
        from comtypes.gen import UIAutomationClient as UIA  # type: ignore

        # CUIAutomation8 (Windows 8+) supports time limits and notification events; the old CUIAutomation
        # object silently ignores them, which lets one slow app freeze the reader for many seconds.
        try:
            self._uia = comtypes.client.CreateObject(UIA.CUIAutomation8, interface=UIA.IUIAutomation)
            self.uia_version = 8
        except Exception:
            self._uia = comtypes.client.CreateObject(UIA.CUIAutomation, interface=UIA.IUIAutomation)
            self.uia_version = 1
        # Bound how long a hung provider can stall this reader thread.
        try:
            from comtypes.gen.UIAutomationClient import IUIAutomation2  # type: ignore
            uia2 = self._uia.QueryInterface(IUIAutomation2)
            uia2.ConnectionTimeout = 1500
            uia2.TransactionTimeout = 2500
        except Exception:
            pass
        # Windows 10 1809 and later, as NVDA does: recover a broken connection to a program without waiting out
        # every call, and merge floods of events (a busy chat page) so Kasa reads the latest, not each one.
        try:
            from comtypes.gen.UIAutomationClient import IUIAutomation6  # type: ignore
            uia6 = self._uia.QueryInterface(IUIAutomation6)
            uia6.ConnectionRecoveryBehavior = 1  # ConnectionRecoveryBehaviorOptions_Enabled
            uia6.CoalesceEvents = 1              # CoalesceEventsOptions_Enabled
        except Exception:
            pass
        self.adapter = WindowsAccessibilityAdapter()

    # ------------------------------------------------------------ deep focus
    # Windows that report focus to UI Automation as "on me" while focus really moves inside an embedded web
    # page or island (WhatsApp Desktop = WinUI 3 + WebView2). See platform_win/winevents.py.
    HOST_CLASSES = frozenset({
        "Microsoft.UI.Content.DesktopChildSiteBridge", "Windows.UI.Composition.DesktopWindowContentBridge",
        "Chrome_WidgetWin_0", "Chrome_WidgetWin_1", "Chrome_RenderWidgetHostHWND", "Intermediate D3D Window",
        "Microsoft.UI.Xaml.Controls.WebView2",
    })
    HOST_CONTROL_TYPES = frozenset({50033, 50032, 50025, 50026})  # pane, window, custom, group

    winevents = None          # FocusWinEvents, set by the runtime
    last_nav_key = 0.0        # time of the last navigation key (Tab, arrows...), set by the runtime
    deep_source = ""          # "winevent" / "search" / "" for the last focused_node() (diagnostics)

    @classmethod
    def is_host_like(cls, class_name: str, control_type: int, name: str) -> bool:
        """True for an empty container that is only hosting the real focus (pure logic, unit tested)."""
        if class_name == "#32769":
            return True  # the desktop root: Windows has lost track of focus inside the foreground program
        return class_name in cls.HOST_CLASSES and control_type in cls.HOST_CONTROL_TYPES and not (name or "").strip()

    # Empty containers Windows sometimes reports for a moment while switching windows. Saying "region" for
    # them is noise; NVDA and JAWS stay quiet and wait for the real control.
    # EXCEL6: Excel's in-cell editor. Typing = in a cell gave it focus for a moment and Kasa read an empty pane
    # in the middle of the formula (16 December).
    SILENT_CLASSES = frozenset({"Windows.UI.Input.InputSite.WindowClass", "ForegroundStaging", "#32769",
                                "ApplicationManager_DesktopShellWindow", "EXCEL6", "ClientView"})

    @classmethod
    def is_silent_container(cls, class_name: str, role_value: str, name: str) -> bool:
        if (name or "").strip() and class_name != "#32769":
            return False
        return role_value == "region" and (class_name in cls.SILENT_CLASSES or class_name in cls.HOST_CLASSES)

    def _is_host(self, el: Any) -> bool:
        try:
            return self.is_host_like(el.CurrentClassName or "", int(el.CurrentControlType or 0), el.CurrentName or "")
        except Exception:
            return False

    def _record_focus_event(self, el: Any) -> None:
        import threading as _th
        import time as _time
        from .winevents import foreground_window
        lock = self.__dict__.setdefault("_fe_lock", _th.Lock())
        with lock:
            self._focus_event = (el, _time.monotonic(), foreground_window()) if el is not None else None
            self._latest_event_el = el
            self.focus_event_count = getattr(self, "focus_event_count", 0) + 1

    def latest_focus_event_is(self, runtime_id: str) -> bool:
        """True when the newest focus event was for the element with ``runtime_id``. Chrome and WhatsApp send
        focus events for the box you are typing in again and again; those must not make Kasa drop the letters
        you type (owner, 25 December: speech kept breaking and coming back while typing)."""
        el = getattr(self, "_latest_event_el", None)
        if el is None or not runtime_id:
            return False
        return self.runtime_key(el) == runtime_id

    def editor_still_focused_after_toast(self, runtime_id: str, hwnd: int, event_count: int) -> bool:
        """Confirm real editor focus after an unrelated shell notification event; fail closed on uncertainty."""
        from .winevents import foreground_window
        from ..core.calm import TOAST_HOSTS, is_notification_popup
        try:
            event = getattr(self, "_latest_event_el", None)
            if not event or not runtime_id or not hwnd or foreground_window() != hwnd:
                return False
            owner = process_name(int(event.CurrentProcessId)).lower().removesuffix(".exe")
            if owner not in TOAST_HOSTS or not (is_notification_popup(event.CurrentClassName or "")
                    or (event.CurrentFrameworkId in ("XAML", "DirectUI")
                        and int(event.CurrentProcessId) != foreground_process_id())):
                return False
            actual = self._uia.GetFocusedElement()
            return bool(actual and not actual.CurrentIsPassword and actual.CurrentHasKeyboardFocus
                        and self.runtime_key(actual) == runtime_id and self._event_belongs_to_foreground(actual)
                        and foreground_window() == hwnd and self.focus_event_count == event_count)
        except Exception:
            return False

    def wa_copy_label(self, runtime_id: str):
        """Use only the exact focused message's raw label and its own sender metadata, not speech formatting."""
        try:
            row = getattr(self, "last_focus_el", None)
            if not row or not runtime_id or self.runtime_key(row) != runtime_id or row.CurrentIsPassword:
                return "", "", ""
            label = row.CurrentName or ""
        except Exception:
            return "", "", ""
        body = ""
        # Some versions expose the text separately from sender and time. Use only an unambiguous
        # body belonging to this row, never a quoted message or truncated Read more preview.
        try:
            from ..apps.chat_rows import has_read_more
            if not has_read_more(label) and "quoted message" not in label.casefold():
                found = row.FindAll(4, self._uia.CreatePropertyCondition(30003, 50020))
                candidates = set()
                for i in range(min(found.Length if found else 0, 80)):
                    item = found.GetElement(i)
                    classes = set((item.CurrentClassName or "").split())
                    value = item.CurrentName or ""
                    if {"selectable-text", "copyable-text"} <= classes and value.strip() and value in label:
                        candidates.add(value)
                if len(candidates) == 1:
                    body = candidates.pop()
        except Exception:
            pass
        button, _ = self.wa_message_menu_button(row)
        try:
            sender = (button.CurrentName or "") if button is not None else ""
        except Exception:
            sender = ""
        return label, sender, body

    def _take_focus_event(self, max_age: float = 3.0) -> Any:
        import time as _time
        lock = self.__dict__.get("_fe_lock")
        if lock is None:
            return None
        with lock:
            ev, self._focus_event = getattr(self, "_focus_event", None), None
        from .winevents import foreground_window
        self._taken_focus_at = 0.0
        if ev is None or _time.monotonic() - ev[1] > max_age:
            return None
        if len(ev) > 2 and ev[2] and ev[2] != foreground_window():
            return None
        if ev[1] < self.last_nav_key:
            return None  # the user has already made another navigation request
        self._taken_focus_at = ev[1]
        return ev[0]

    from ..core.browser_tabs import WEB_ENGINES as WEB_HOST_PROCESSES  # every browser, and WebView2

    def _event_belongs_to_foreground(self, el: Any) -> bool:
        try:
            pid = int(el.CurrentProcessId)
        except Exception:
            return False
        fg = foreground_process_id()
        if pid == fg:
            return True
        from ..apps.sound_recorder import is_sound_recorder
        fg_app, owner = process_name(fg).lower(), process_name(pid).lower()
        if fg_app == "applicationframehost" and is_sound_recorder(fg_app, foreground_window_title()):
            return is_sound_recorder(owner)
        return fg_app != "explorer" and owner in self.WEB_HOST_PROCESSES

    def focused_element(self, poll: bool = False) -> Any:
        """The focused UIA element, looking inside hosts that hide the real focus. Raises like GetFocusedElement."""
        import time as _time
        from .winevents import foreground_window

        now = _time.monotonic()
        hwnd = foreground_window()
        if poll:
            if hwnd != getattr(self, "_observed_hwnd", None):
                self._observed_hwnd = hwnd
                self._foreground_since = now
                self._deep_host = self._deep_el = self._event_el = None
                self.activation_retry_at = 0.0
            self.deep_source = ""
            # NVDA's way: the focus event names the element that took focus. Use it straight away; asking
            # Windows "what has focus?" afterwards can still return the old control (Alt+Tab switcher, menus,
            # web pages), which made Kasa late or silent until a key was released.
            ev = self._take_focus_event(max_age=1.0)
            if ev and not self._is_host(ev) and hwnd == foreground_window() and self._accept_event(ev):
                if hwnd != foreground_window():
                    return None
                self._event_el, self._event_time, self._event_hwnd = ev, getattr(self, "_taken_focus_at", now), hwnd
                self._deep_el, self.deep_source = ev, "event"
                self.activation_retry_at = 0.0
                return ev
        last = getattr(self, "_event_el", None)
        if (last and hwnd and hwnd == getattr(self, "_event_hwnd", None)
                and now - getattr(self, "_event_time", 0.0) < 1.5
                and getattr(self, "_event_time", 0.0) >= self.last_nav_key):
            return last  # no newer event: keep it rather than flip back to a stale answer
        self._event_el = None
        el = self._uia.GetFocusedElement()
        if hwnd != foreground_window():
            return None  # the provider answered after Alt+Tab; do not inspect its old tree
        is_host = bool(el and self._is_host(el))
        if hwnd != foreground_window():
            return None
        if is_host:
            deep = self._deep_focus(el, poll)
            if hwnd != foreground_window():
                return None
            if deep:
                return deep
        elif poll:
            self.activation_retry_at = 0.0
        return el

    SHELL_PROCESSES = frozenset({"explorer", "searchhost", "startmenuexperiencehost", "shellexperiencehost",
                                 "applicationframehost", "textinputhost", "lockapp"})

    def _accept_event(self, el: Any) -> bool:
        """Focus events from the foreground program, its web views, or Windows itself (Alt+Tab, Start)."""
        try:
            pid = int(el.CurrentProcessId)
        except Exception:
            return False
        fg = foreground_process_id()
        if pid == fg:
            return True
        name = process_name(pid).lower()
        from ..apps.sound_recorder import is_sound_recorder
        if (process_name(fg).lower() == "applicationframehost"
                and is_sound_recorder("applicationframehost", foreground_window_title()) and is_sound_recorder(name)):
            return True
        return (name in self.SHELL_PROCESSES
                or (process_name(fg).lower() != "explorer" and name in self.WEB_HOST_PROCESSES))

    def _deep_focus(self, host: Any, poll: bool) -> Any:
        import time as _time
        from .winevents import foreground_window
        hwnd = foreground_window()
        def current():
            return hwnd == foreground_window()
        try:
            key = self.runtime_key(host) + "|" + str(hwnd)
        except Exception:
            key = self.runtime_key(host)
        if not current():
            return None
        if key != getattr(self, "_deep_host", None):
            self._deep_host, self._deep_el = key, None
            self._searched_for, self._searches = 0.0, 0
            self._webview_el = None
            self._webview_needs_wake = True
            self.activation_retry_at = 0.0
        if not poll:
            return getattr(self, "_deep_el", None)
        self.deep_source = ""
        uev = self._take_focus_event()
        if uev is not None and not self._is_host(uev) and current() and self._event_belongs_to_foreground(uev):
            if not current():
                return None
            self._deep_el, self.deep_source = uev, "event"
            self.activation_retry_at = 0.0
            return uev
        ev = self.winevents.take() if self.winevents is not None else None
        if ev is not None and ev[3] >= self.last_nav_key:
            el = self._element_from_winevent(ev)
            if not current():
                return None
            if el:
                self._deep_el, self.deep_source = el, "winevent"
                self.activation_retry_at = 0.0
                return el
        wake = getattr(self, "_webview_needs_wake", False) and self._deep_el is None
        if wake:
            self._webview_needs_wake = False
            from .winevents import wake_web_accessibility
            from ..apps.whatsapp import is_whatsapp
            from ..apps.sound_recorder import is_sound_recorder
            import threading

            app = process_name(foreground_process_id()).casefold()
            if is_sound_recorder(app, foreground_window_title()):
                el = self._find_keyboard_focus()
                if not current():
                    return None
                if el is not None:
                    self._deep_el, self.deep_source = el, "recorder activation"
                    return el
                self.activation_retry_at = _time.monotonic() + 0.22
                return None
            if app == "explorer":
                return None  # the desktop root is a transition state, never scan the shell.
            thread = getattr(self, "_webview_wake_thread", None)
            if thread is None or not thread.is_alive():
                self._webview_wake_thread = threading.Thread(
                    target=wake_web_accessibility, args=(hwnd,),
                    name="kasa-wake-webview", daemon=True)
                self._webview_wake_thread.start()
            self._wake_webview(host)
            if not current():
                return None
            if is_whatsapp(app):
                # A full WinUI descendants scan can stall focus for seconds. Probe only the WebView.
                el = self._find_keyboard_focus(scoped_only=True)
                if not current():
                    return None
                if el is not None:
                    self._deep_el, self.deep_source = el, "activation search"
                    return el
                self.activation_retry_at = _time.monotonic() + 0.22
        retry_at = getattr(self, "activation_retry_at", 0.0)
        if retry_at and _time.monotonic() >= retry_at:
            self.activation_retry_at = 0.0
            from ..apps.sound_recorder import is_sound_recorder
            native_recorder = is_sound_recorder(process_name(foreground_process_id()), foreground_window_title())
            if not native_recorder and getattr(self, "_webview_el", None) is None:
                self._wake_webview(host)
                if not current():
                    return None
            el = self._find_keyboard_focus() if native_recorder else self._find_keyboard_focus(scoped_only=True)
            if not current():
                return None
            if el is not None:
                self._deep_el, self.deep_source = el, "activation retry"
                return el
        # No usable WinEvent: after a navigation key, look for the element that has keyboard focus.
        now, nav = _time.monotonic(), self.last_nav_key
        if nav and nav != self._searched_for:
            self._searched_for, self._searches = nav, 0
        if nav < getattr(self, "_foreground_since", 0.0) or getattr(self, "_event_time", 0.0) >= nav:
            nav = 0.0  # Ignore navigation from the previous window or already covered by a focus event.
        if nav and self._searches < 2 and now - nav >= (0.12 if self._searches == 0 else 0.6):
            self._searches += 1
            from ..apps.whatsapp import is_whatsapp
            app = process_name(foreground_process_id()).casefold()
            if app == "explorer":
                return None
            if is_whatsapp(app) and getattr(self, "_webview_el", None) is None:
                self._wake_webview(host)
                if not current():
                    return None
            el = self._find_keyboard_focus(scoped_only=is_whatsapp(app))
            if not current():
                return None
            if el is not None and self.runtime_key(el) != self.runtime_key(getattr(self, "_deep_el", None) or host):
                self._deep_el, self.deep_source = el, "search"
                self.activation_retry_at = 0.0
        return getattr(self, "_deep_el", None) if current() else None

    WEBVIEW_CLASSES = ("Microsoft.UI.Xaml.Controls.WebView2", "Chrome_RenderWidgetHostHWND", "Chrome_WidgetWin_0")

    def _wake_webview(self, host: Any) -> None:
        """Find the embedded web view and ask for its first child: that switches Chromium's accessibility on."""
        try:
            from .winevents import foreground_window
            hwnd = foreground_window()
            if process_name(foreground_process_id()).lower() == "explorer":
                return  # the desktop and taskbar have no embedded web view
            top = self._uia.ElementFromHandle(hwnd)
            if hwnd != foreground_window():
                return
            conds = [self._uia.CreatePropertyCondition(30012, c) for c in self.WEBVIEW_CLASSES]
            cond = self._uia.CreateOrConditionFromArray(conds) if hasattr(self._uia, "CreateOrConditionFromArray") \
                else self._uia.CreateOrCondition(conds[0], conds[1])
            wv = top.FindFirst(4, cond)
            if wv and hwnd == foreground_window():
                self._webview_el = wv
                walker = self._uia.RawViewWalker
                child = walker.GetFirstChildElement(wv)
                if child and hwnd == foreground_window():
                    _ = child.CurrentName  # touching the content builds the page's accessibility tree
        except Exception as exc:
            self.last_error = f"web view wake failed: {exc}"

    def _element_from_winevent(self, ev, any_window: bool = False) -> Any:
        """``any_window``: also popups (Chrome's address bar suggestions live in their own small window);
        the caller then checks the element belongs to the program you are typing in."""
        hwnd, id_object, id_child, _t = ev
        try:
            from .winevents import foreground_window, root_window
            fg = foreground_window()
            if fg and not any_window and root_window(hwnd) != fg:
                return None  # focus event from another window
            import ctypes
            from comtypes.automation import VARIANT  # type: ignore
            if not hasattr(self, "_IAccessible"):
                import comtypes.client  # type: ignore
                comtypes.client.GetModule("oleacc.dll")
                from comtypes.gen.Accessibility import IAccessible  # type: ignore
                self._IAccessible = IAccessible
            acc = ctypes.POINTER(self._IAccessible)()
            child = VARIANT()
            oleacc = ctypes.oledll.oleacc
            oleacc.AccessibleObjectFromEvent(ctypes.c_void_p(hwnd), ctypes.c_long(id_object),
                                             ctypes.c_long(id_child), ctypes.byref(acc), ctypes.byref(child))
            if not acc:
                return None
            child_id = child.value if isinstance(child.value, int) else 0
            el = self._element_from_accessible(acc, child_id)
            if not el or self._is_host(el):
                return None
            return el
        except Exception as exc:
            self.last_error = f"WinEvent focus not usable: {exc}"
            return None

    def _element_from_accessible(self, acc, child_id: int) -> Any:
        """UI Automation from an MSAA object. When focus is on a child that is its own object (child id not 0),
        ElementFromIAccessible refuses the pair with "The parameter is incorrect" (103 times in one evening's
        log, each sending Kasa to a slower search). Ask the parent for that child first and use it directly."""
        if child_id:
            try:
                sub = acc.accChild(child_id)
                if sub:
                    whole = sub.QueryInterface(self._IAccessible)
                    if whole:
                        return self._uia.ElementFromIAccessible(whole, 0)
            except Exception:
                pass  # a simple child (no object of its own): the pair below is the right way to ask
        return self._uia.ElementFromIAccessible(acc, child_id)

    def _search_near_last_focus(self, cond) -> Any:
        """Arrowing through a list moves focus to a neighbour, so look two levels above the last focused item
        first: a few dozen elements instead of the whole web view (about 70 ms per key in WhatsApp)."""
        last = getattr(self, "_deep_el", None)
        if last is None:
            return None
        try:
            walker = self._uia.ControlViewWalker
            area = walker.GetParentElement(last)
            if area:
                grand = walker.GetParentElement(area)
                if grand and not self._is_host(grand):
                    area = grand
            if not area or self._is_host(area):
                return None
            found = area.FindAll(4, cond)
            best = None
            for i in range(found.Length if found else 0):
                el = found.GetElement(i)
                if not self._is_host(el):
                    best = el
            return best
        except Exception:
            return None  # the old item is gone: fall back to the full search

    def _find_keyboard_focus(self, *, scoped_only: bool = False) -> Any:
        try:
            import time as _time
            from .winevents import foreground_window
            hwnd = foreground_window()
            t0 = _time.monotonic()
            cond = self._uia.CreatePropertyCondition(30008, True)  # HasKeyboardFocus
            near = self._search_near_last_focus(cond)
            if hwnd != foreground_window():
                return None
            if near is not None:
                self.last_error = (f"keyboard focus search: near last item, "
                                   f"{int((_time.monotonic() - t0) * 1000)} ms")
                return near
            # Search only inside the web view when there is one: the whole window took 2.7 s in WhatsApp.
            top = getattr(self, "_webview_el", None)
            if not top:
                if scoped_only:
                    return None
                top = self._uia.ElementFromHandle(hwnd)
            if hwnd != foreground_window():
                return None
            found = top.FindAll(4, cond)  # TreeScope_Descendants
            if hwnd != foreground_window():
                return None
            best = None
            n = found.Length if found else 0
            for i in range(n):
                if hwnd != foreground_window():
                    return None
                el = found.GetElement(i)
                if not self._is_host(el):
                    best = el  # document order: the deepest/last match is the real focus
            scope = "webview" if getattr(self, "_webview_el", None) is not None else "window"
            self.last_error = (f"keyboard focus search: {n} matches, scope={scope}, "
                               f"{int((_time.monotonic() - t0) * 1000)} ms, uia events={getattr(self, 'focus_event_count', 0)}, "
                               f"winevents={self.winevents.store.count if self.winevents is not None else 0}")
            return best
        except Exception as exc:
            self.last_error = f"keyboard focus search failed: {exc}"
            return None

    def focused_node(self) -> Optional[AccessibleNode]:
        from .winevents import foreground_window
        hwnd = foreground_window()
        try:
            el = self.focused_element(poll=True)
        except Exception as exc:
            self.last_error = f"GetFocusedElement failed: {exc}"
            return None
        if not el or hwnd != foreground_window():
            return None
        self.last_focus_el = el
        node = self.element_to_node(el)
        return node if hwnd == foreground_window() else None

    def nearest_buffer_index(self, buffer, el: Any = None) -> Optional[int]:
        """Where focus is in the browse copy when the focused element itself is not in it.

        Keeps browse mode where you are instead of jumping to the top: looks at the focused element's contents
        first (a focused group or editor -> its first line), then at its parents (a focused span -> its link).
        """
        el = el if el is not None else getattr(self, "last_focus_el", None)
        if el is None or buffer is None or not buffer.items:
            return None
        index = {}
        for i, it in enumerate(buffer.items):
            index.setdefault(it.key, i)
        walker = self._uia.ControlViewWalker
        try:
            queue_, seen = [el], 0
            while queue_ and seen < 40:
                cur = queue_.pop(0)
                seen += 1
                child = walker.GetFirstChildElement(cur)
                while child and seen < 40:
                    k = self.runtime_key(child)
                    if k in index:
                        return index[k]
                    queue_.append(child)
                    child = walker.GetNextSiblingElement(child)
            cur = walker.GetParentElement(el)
            for _ in range(20):
                if not cur:
                    break
                k = self.runtime_key(cur)
                if k in index:
                    return index[k]
                cur = walker.GetParentElement(cur)
        except Exception:
            return None
        return None

    def focus_containers(self, el: Any = None, max_steps: int = 10, budget_s: float = 0.06) -> list:
        """The containers above the focused control, outermost first (for NVDA-style "entering" speech).
        Stops at the top-level window, after ``max_steps`` parents, or when ``budget_s`` is used up, so a slow
        program can never hold up the focus announcement."""
        import time as _time
        from ..core.focus_context import Container, ROLE_WORDS
        el = el if el is not None else getattr(self, "last_focus_el", None)
        if el is None:
            return []
        out = []
        started = _time.monotonic()
        try:
            walker = self._uia.ControlViewWalker
            root = self._uia.GetRootElement()
            cur = walker.GetParentElement(el)
            for _ in range(max_steps):
                if not cur or self._uia.CompareElements(cur, root) or _time.monotonic() - started > budget_s:
                    break
                ct = int(cur.CurrentControlType or 0)
                dialog = _state_property(cur, False, UIA_IS_DIALOG, (bool,)) is True or cur.CurrentClassName == "#32770"
                if ct in ROLE_WORDS or dialog:
                    out.append(Container(self.runtime_key(cur), 50032 if dialog else ct, cur.CurrentName or "",
                                         cur.CurrentClassName or "", None, dialog))
                cur = walker.GetParentElement(cur)
        except Exception as exc:
            self.last_error = f"focus containers: {exc}"
        out.reverse()
        return out

    # ------------------------------------------------------------- object navigation (Kasa+N)
    def element_in_window(self, el: Any, hwnd: int) -> bool:
        """Verify ancestry against the foreground window, not merely a matching process."""
        if not el or not hwnd:
            return False
        try:
            top = self._uia.ElementFromHandle(hwnd)
            walker = self._uia.ControlViewWalker
            cur = el
            for _ in range(64):
                if not cur:
                    return False
                if self._uia.CompareElements(cur, top):
                    return True
                parent = walker.GetParentElement(cur)
                if not parent or self._uia.CompareElements(parent, cur):
                    return False
                cur = parent
        except Exception:
            pass
        return False

    def explore_move(self, el: Any, where: str) -> Any:
        """The parent, first child, next or previous object of ``el`` (None when there is none)."""
        try:
            w = self._uia.ControlViewWalker
            target = {"parent": w.GetParentElement, "child": w.GetFirstChildElement,
                      "next": w.GetNextSiblingElement, "previous": w.GetPreviousSiblingElement}[where](el)
            if target and where == "parent" and self._uia.CompareElements(target, self._uia.GetRootElement()):
                return None  # above the desktop there is nothing to explore
            return target or None
        except Exception as exc:
            self.last_error = f"object navigation: {exc}"
            return None

    def explore_flat(self, el: Any, forward: bool) -> Any:
        """The next (or previous) object in reading order through the whole tree, as NVDA's flattened view:
        forward goes into children first, then siblings, then the parent's next sibling."""
        try:
            w = self._uia.ControlViewWalker
            root = self._uia.GetRootElement()
            if forward:
                child = w.GetFirstChildElement(el)
                if child:
                    return child
                cur = el
                for _ in range(200):
                    if not cur or self._uia.CompareElements(cur, root):
                        break
                    nxt = w.GetNextSiblingElement(cur)
                    if nxt:
                        return nxt
                    parent = w.GetParentElement(cur)
                    if parent and self._uia.CompareElements(parent, cur):
                        break
                    cur = parent
                return None
            prev = w.GetPreviousSiblingElement(el)
            if not prev:
                parent = w.GetParentElement(el)
                return None if not parent or self._uia.CompareElements(parent, root) else parent
            for _ in range(200):  # down to the last descendant of the previous sibling
                last = w.GetLastChildElement(prev)
                if not last:
                    break
                prev = last
            return prev
        except Exception as exc:
            self.last_error = f"object navigation: {exc}"
            return None

    def element_at_point(self, x: int, y: int) -> Any:
        try:
            from ctypes import wintypes
            return self._uia.ElementFromPoint(wintypes.POINT(x, y))
        except Exception:
            return None

    def pictures_in(self, el: Any, limit: int = 30) -> list:
        """(name, (left, top, width, height)) of the images inside an element (stickers, photos, GIFs)."""
        out = []
        try:
            found = el.FindAll(4, self._uia.CreatePropertyCondition(30003, 50006))  # Descendants, ControlType Image
            for i in range(min(found.Length, limit)):
                im = found.GetElement(i)
                r = im.CurrentBoundingRectangle
                out.append(((im.CurrentName or "").strip(), (r.left, r.top, r.right - r.left, r.bottom - r.top)))
        except Exception:
            pass
        return out

    def line_at_point(self, el: Any, x: int, y: int) -> str:
        """The line of text under the mouse."""
        return self.text_at_point(el, x, y, "line")

    def text_at_point(self, el: Any, x: int, y: int, unit: str) -> str:
        """Read a UIA text unit at the pointer without moving focus or the system caret."""
        try:
            if el is None or el.CurrentIsPassword:
                return ""
            from ctypes import wintypes
            from comtypes.gen.UIAutomationClient import IUIAutomationTextPattern  # type: ignore
            pat = el.GetCurrentPattern(self.TEXT_PATTERN_ID)
            if not pat:
                return ""
            rng = pat.QueryInterface(IUIAutomationTextPattern).RangeFromPoint(wintypes.POINT(x, y))
            rng.ExpandToEnclosingUnit({"character": 0, "word": 2, "line": 3, "paragraph": 4}[unit])
            raw = rng.GetText(400) or ""
            if unit == "character":
                from ..core.typing_echo import speakable_char
                return speakable_char(raw) if raw else ""
            return " ".join(raw.split())
        except Exception:
            return ""

    def rect_of(self, el: Any):
        """(left, top, right, bottom) of an element on screen, or None."""
        try:
            r = el.CurrentBoundingRectangle
            return (r.left, r.top, r.right, r.bottom)
        except Exception:
            return None

    def describe(self, el: Any) -> str:
        try:
            node = self.element_to_node(el)
            return node.to_summary() or node.role.value
        except Exception:
            return "unknown"

    def inner_names(self, el: Any, limit: int = 12) -> list:
        """Names of the text, picture and button items inside ``el`` (oldest first, no repeats). WhatsApp call
        rows and some list items have no name of their own: their words are in these."""
        out: list = []
        # Walk at most 60 elements, oldest first. FindAll(Descendants) made the provider list everything under
        # the element first, which on a large container (the WhatsApp host) took over 13 seconds.
        try:
            walker = self._uia.ControlViewWalker
            queue, visited = [el], 0
            while queue and visited < 60 and len(out) < limit:
                parent = queue.pop(0)
                child = walker.GetFirstChildElement(parent)
                while child and visited < 60 and len(out) < limit:
                    visited += 1
                    name = (child.CurrentName or "").strip()
                    if name and name not in out:
                        out.append(name)
                    queue.append(child)
                    child = walker.GetNextSiblingElement(child)
        except Exception:
            pass
        return out

    def element_text(self, el: Any) -> str:
        """The words of an object, for copying: its name and value, or all its text."""
        try:
            node = self.element_to_node(el)
            if node.is_protected:
                return ""
            parts = [p for p in (node.name, node.value) if p]
            return " ".join(dict.fromkeys(parts)) or (self.visible_text(el) or "")
        except Exception:
            return ""

    def text_from_caret(self, max_chars: int = 60000) -> Optional[str]:
        """The text from the caret to the end of the focused document or edit (say all in Word, Notepad)."""
        try:
            from comtypes.gen.UIAutomationClient import IUIAutomationTextPattern  # type: ignore
            el = getattr(self, "last_focus_el", None) or self.focused_element()
            if el is None or el.CurrentIsPassword:
                return None
            pat = el.GetCurrentPattern(self.TEXT_PATTERN_ID)
            if not pat:
                return None
            pat = pat.QueryInterface(IUIAutomationTextPattern)
            sel = pat.GetSelection()
            doc = pat.DocumentRange
            rng = sel.GetElement(0).Clone() if sel and sel.Length else doc.Clone()
            rng.MoveEndpointByRange(1, doc, 1)  # End of the range to the end of the document
            return rng.GetText(max_chars)
        except Exception as exc:
            self.last_error = f"say all text: {exc}"
            return None

    def document_text(self, max_chars: int = 200000) -> Optional[str]:
        """The whole text of the focused document or edit, without moving the caret (Continue Reading)."""
        try:
            from comtypes.gen.UIAutomationClient import IUIAutomationTextPattern  # type: ignore
            el = getattr(self, "last_focus_el", None) or self.focused_element()
            if el is None or el.CurrentIsPassword:
                return None
            pat = el.GetCurrentPattern(self.TEXT_PATTERN_ID)
            if not pat:
                return None
            return pat.QueryInterface(IUIAutomationTextPattern).DocumentRange.GetText(max_chars)
        except Exception as exc:
            self.last_error = f"document text: {exc}"
            return None

    def message_row_of(self, el: Any, max_steps: int = 8) -> Any:
        """The WhatsApp message row that contains ``el`` (a Read more button), or None."""
        from ..apps.chat_rows import is_marked_row
        try:
            walker = self._uia.ControlViewWalker
            cur = el
            for _ in range(max_steps):
                if not cur:
                    return None
                if is_marked_row(cur.CurrentClassName or ""):
                    return cur
                cur = walker.GetParentElement(cur)
        except Exception:
            return None
        return None

    def _read_more_under(self, top: Any, limit: int = 400):  # noqa: C901
        """(the Read more button inside ``top`` or None, how many parts were looked at). Read more comes after
        all the text, so look from the end backwards: on 23 December a 904-letter message used up a 234-part
        search from the start before reaching it."""
        from ..apps.chat_rows import is_read_more_button
        # The raw view: WhatsApp sometimes draws Read more as plain text inside the message, which the control
        # view leaves out (owner, 20 December: long messages stopped where WhatsApp cut them).
        walker = self._uia.RawViewWalker
        stack, seen = [top], 0
        tails = self.__dict__.setdefault("_read_more_tails", [])
        while stack and seen < limit:
            cur = stack.pop()
            children = []
            child = walker.GetLastChildElement(cur)
            while child and seen < limit:
                seen += 1
                name = child.CurrentName or ""
                if is_read_more_button(name):
                    return child, seen
                if len(tails) < 6 and _ENDS_READ_MORE.search(name[-40:]) and _tail_kind(child):
                    # Read more written at the end of a part's own text (a status caption): kept to try with
                    # Invoke only, never a click, which would pause or skip a status.
                    tails.append(child)
                children.append(child)
                child = walker.GetPreviousSiblingElement(child)
            stack.extend(reversed(children))  # depth first, last child first
        return None, seen

    def _invoke_only(self, el: Any) -> bool:
        from comtypes.gen.UIAutomationClient import (  # type: ignore
            IUIAutomationInvokePattern, IUIAutomationLegacyIAccessiblePattern)
        try:
            pattern = el.GetCurrentPattern(10000)
            if pattern:
                pattern.QueryInterface(IUIAutomationInvokePattern).Invoke()
                return True
        except Exception:
            pass
        try:
            pattern = el.GetCurrentPattern(10018)
            if pattern:
                pattern.QueryInterface(IUIAutomationLegacyIAccessiblePattern).DoDefaultAction()
                return True
        except Exception:
            pass
        return False

    def expand_fully(self, row: Any, press: bool = True, guard=None, rounds: int = 4) -> Optional[str]:
        """Open Read more until the message stops growing. WhatsApp opens a very long message in stages: the first
        Read more gave 3,954 letters and a second one, found only on a later visit, gave 5,901 (owner, 26
        December), so the rest of the message was never heard."""
        full = self.expand_read_more(row, press=press, guard=guard)
        if not full or not press:
            return full
        opened = self.__dict__.setdefault("_opened_messages", {})
        for _ in range(rounds):
            if guard is not None and not guard():
                break
            try:
                key = self.runtime_key(row)
                row.CurrentName  # still there?
            except Exception:
                break  # WhatsApp rebuilt it: the next visit opens the rest
            opened.pop(key, None)  # it grew: allow pressing its next Read more
            more = self.expand_read_more(row, press=True, guard=guard)
            if not more or len(more) <= len(full) + 20:
                break
            full = more
        return full

    def provider_text(self, el: Any, max_chars: int = 200000) -> str:
        """The whole text of ``el`` as the page's own text provider (UI Automation TextPattern) gives it:
        RangeFromChild on the nearest document around it. A name is a label and can be cut short; the text
        provider is the content, so a long message is read in full whatever its name holds. '' when the page
        has no text provider for it."""
        try:
            from comtypes.gen.UIAutomationClient import IUIAutomationTextPattern  # type: ignore
            if el is None or el.CurrentIsPassword:
                return ""
            walker = self._uia.ControlViewWalker
            cur = el
            for _ in range(30):
                cur = walker.GetParentElement(cur)
                if not cur:
                    return ""
                pat = None
                try:
                    pat = cur.GetCurrentPattern(self.TEXT_PATTERN_ID)
                except Exception:
                    pat = None
                if pat:
                    rng = pat.QueryInterface(IUIAutomationTextPattern).RangeFromChild(el)
                    return (rng.GetText(max_chars) or "") if rng else ""
        except Exception as exc:
            self.last_error = f"provider text: {exc}"
        return ""

    def refocus_message(self, row: Any, label: str, guard=None) -> bool:
        """After Read more, WhatsApp rebuilds the message and keyboard focus falls off it: arrows then did nothing
        and focus later jumped to the newest message (owner, 25 December). Put focus back on the same message:
        the row itself if it still exists, else the row whose text starts as the message did."""
        import time as _time
        # Windows can still report focus on the old copy of the message although WhatsApp has lost it (owner,
        # 26 December): never trust that. Let WhatsApp finish rebuilding, then focus the rebuilt message.
        deadline = _time.monotonic() + 0.8

        def valid():
            return _time.monotonic() < deadline and (guard is None or guard())

        _time.sleep(0.2)
        if not valid():
            return False
        focused = None
        try:
            focused = self.focused_element()
        except Exception:
            pass
        probe = " ".join((label or "").split())[:60]
        if len(probe) < 20:
            try:
                if valid() and row is not None and (row.CurrentName or "") and valid():
                    row.SetFocus()
                    return True
            except Exception:
                pass
            return False
        try:
            uia = self._uia
            walker = uia.ControlViewWalker
            condition = uia.CreatePropertyCondition(30009, True)  # keyboard focusable
            cur = row if row is not None else focused
            try:
                if cur is not None:
                    cur.CurrentName  # still there?
            except Exception:
                cur = focused
            for _ in range(12):
                if not cur or not valid():
                    return False
                from ..apps.chat_rows import is_message_row
                try:
                    found = cur.FindAll(4, condition)
                    count = min(found.Length, 100)
                except Exception:
                    count, found = 0, None
                rows = []
                for i in range(count):
                    if not valid():
                        return False
                    try:
                        item = found.GetElement(i)
                        # Kasa's message rule: many messages carry no class names (owner, 26 December).
                        if is_message_row(item.CurrentClassName or "", "region", item.CurrentName or ""):
                            rows.append(item)
                    except Exception:
                        continue  # a dead copy left by Read more
                if len(rows) >= 2:
                    for item in rows:
                        try:
                            if (" ".join((item.CurrentName or "").split()).startswith(probe)
                                    and valid()):
                                item.SetFocus()
                                return True
                        except Exception:
                            continue
                    break
                cur = walker.GetParentElement(cur)
        except Exception as exc:
            self.last_error = f"refocus message: {exc}"
        try:
            if valid() and row is not None and (row.CurrentName or "") and valid():
                row.SetFocus()
                return True
        except Exception:
            pass
        return False

    def descendant_text(self, top: Any, limit: int = 600) -> str:
        """The words of the text parts inside ``top``, in reading order. WhatsApp keeps a message's name as it
        was before Read more, while the text inside grows (owner, 25 December: Read more was pressed, the whole
        message was on screen, and Kasa still stopped where WhatsApp had cut it)."""
        walker = self._uia.RawViewWalker
        words, seen, stack = [], 0, [top]
        while stack and seen < limit:
            cur = stack.pop()
            kids = []
            child = walker.GetFirstChildElement(cur)
            while child and seen < limit:
                seen += 1
                kids.append(child)
                child = walker.GetNextSiblingElement(child)
            for child in kids:
                try:
                    if getattr(child, "CurrentControlType", 0) == 50020:
                        name = (child.CurrentName or "").strip()
                        if name:
                            words.append(name)
                except Exception:
                    pass
            stack.extend(reversed(kids))  # depth first, in reading order
        return " ".join(words)

    def _read_more_beside(self, row: Any, limit: int = 120):
        """(a Read more inside the row's parent and inside the row's own area on screen, how many parts looked)."""
        try:
            parent = self._uia.RawViewWalker.GetParentElement(row)
            if not parent:
                return None, 0
            r = row.CurrentBoundingRectangle
            button, seen = self._read_more_under(parent, limit)
            if button is None:
                return None, seen
            b = button.CurrentBoundingRectangle
            inside = (b.top >= r.top - 4 and b.bottom <= r.bottom + 40 and b.left >= r.left - 40
                      and b.right <= r.right + 40)
            return (button if inside else None), seen
        except Exception:
            return None, 0

    def _press_read_more(self, button: Any, guard=None) -> bool:
        """Press Read more however WhatsApp lets it be pressed: Invoke, the older default action, the same on
        its parent (when Read more is text inside a clickable span), and last a click at its centre."""
        from comtypes.gen.UIAutomationClient import (  # type: ignore
            IUIAutomationInvokePattern, IUIAutomationLegacyIAccessiblePattern)
        targets = [button]
        try:
            parent = self._uia.RawViewWalker.GetParentElement(button)
            if parent:
                targets.append(parent)
        except Exception:
            pass
        for target in targets:
            if guard is not None and not guard():
                return False
            try:
                pattern = target.GetCurrentPattern(10000)
                if pattern:
                    pattern.QueryInterface(IUIAutomationInvokePattern).Invoke()
                    return True
            except Exception:
                pass
            try:
                pattern = target.GetCurrentPattern(10018)
                if pattern:
                    pattern.QueryInterface(IUIAutomationLegacyIAccessiblePattern).DoDefaultAction()
                    return True
            except Exception:
                pass
        try:
            from . import mouse
            r = button.CurrentBoundingRectangle
            point = mouse.centre((r.left, r.top, r.right, r.bottom))
            if point is not None and mouse.on_screen(point) and (guard is None or guard()):
                here = mouse.position()
                mouse.click(*point)
                mouse.move(*here)  # the pointer goes back where it was
                return True
        except Exception:
            pass
        return False

    def expand_read_more(self, row: Any, press: bool = True, timeout: float = 1.5, guard=None) -> Optional[str]:
        """Press the Read more button inside a message row (unless it was already pressed) and wait for the row
        to grow. Returns the row's new full label, or None if nothing changed in time."""
        import time as _time
        from ..apps.chat_rows import has_read_more
        if row is None or (guard is not None and not guard()):
            return None
        try:
            before = row.CurrentName or ""
            key = None
            try:
                key = self.runtime_key(row)
            except Exception:
                pass
            opened = self.__dict__.setdefault("_opened_messages", {})
            if press and key is not None and opened.get(key, -1) >= len(before) > 0:
                # Kasa already opened this message and it has not grown since: never press it again (a second
                # press on 25 December changed nothing and only risked pressing something else).
                press = False
            if press:
                self._read_more_tails = []
                button, seen = self._read_more_under(row)
                if button is None:
                    # WhatsApp often focuses the message bubble while Read more sits in the row around it
                    # (16 December: a 1092-letter message never opened). Look in that one row, never wider.
                    outer = self.message_row_of(row)
                    if outer is not None:
                        button, more = self._read_more_under(outer)
                        seen += more
                if button is None:
                    # Newer WhatsApp puts Read more beside the message text, one level up, not inside it. Look
                    # there too, but only at parts drawn inside this message, never the next message's.
                    button, more = self._read_more_beside(row)
                    seen += more
                tails = list(getattr(self, "_read_more_tails", []))
                if button is None and tails:
                    # Status captions (owner, 25 December: DJ's status, "label says read more", no button in 280
                    # parts): Read more is the end of a text part. Invoke that part, or the one around it.
                    for part in tails:
                        if guard is not None and not guard():
                            return None
                        try:
                            parent = self._uia.RawViewWalker.GetParentElement(part)
                        except Exception:
                            parent = None
                        parent_ok = False
                        try:
                            parent_ok = bool(parent) and parent.CurrentControlType in (50000, 50005)
                        except Exception:
                            pass
                        if self._invoke_only(part) or (parent_ok and self._invoke_only(parent)):
                            button = part
                            break
                    if button is not None:
                        end = _time.monotonic() + timeout
                        while _time.monotonic() < end:
                            _time.sleep(0.06)
                            now = row.CurrentName or ""
                            if now != before:
                                return now
                        inner = self.element_text(row) or ""
                        if len(inner) > len(before) + 20:
                            return inner
                        self.last_read_more = f"Read more at the end of {len(tails)} text parts; pressing it changed nothing"
                        return None
                if button is None:
                    # Already opened (by WhatsApp, by you, or by Kasa a moment ago) while the message's name still
                    # holds only the shortened part: the text inside is the whole message.
                    try:
                        inner = self.descendant_text(row)
                    except Exception:
                        inner = ""
                    from ..apps.chat_rows import rest_after_expand, tidy_row_for_speech, without_read_more
                    rest = rest_after_expand(before, inner) if len(inner) > len(before) + 40 else ""
                    whole = without_read_more(tidy_row_for_speech(inner))
                    # Only when the text inside goes on past the last words of the name: a quoted reply or a link
                    # preview inside the message must never make Kasa read the message again.
                    if rest and rest != whole and len(rest) >= 40:
                        self.last_read_more = "already open; read from the text inside"
                        return inner
                if button is None:
                    # No Read more anywhere in the message: it may still be longer than its name. Ask the page's
                    # text provider for the message's real content before deciding it is complete.
                    from ..apps.chat_rows import rest_after_expand as _rest
                    whole_text = self.provider_text(row)
                    if len(whole_text) > len(before) + 40 and len(_rest(before, whole_text)) >= 40:
                        self.last_read_more = "complete text from the page's text provider"
                        if key is not None:
                            opened[key] = len(whole_text)
                        return whole_text
                if button is None:
                    kinds = []
                    for part in tails:
                        try:
                            kinds.append(f"{part.CurrentControlType}/{len(part.CurrentName or '')}")
                        except Exception:
                            pass
                    shape = ""
                    if len(before) > 2000:
                        # A very long message (owner, 25 December: a story of 3797 letters "did not go beyond").
                        # Record its shape only, never its words: how much text is inside, and how it ends.
                        try:
                            inner_len = len(self.descendant_text(row) or "")
                        except Exception:
                            inner_len = -1
                        tail = before.rstrip()[-1:] if before.strip() else ""
                        shape = (f"; long message: inner text {inner_len} letters, name ends with "
                                 f"{'an ellipsis' if tail in '…' and tail else repr('letter' if tail.isalnum() else tail)}")
                    self.last_read_more = (f"no Read more button in {seen} parts"
                                           + (f"; ends in read more: {', '.join(kinds)}" if kinds else "") + shape)
                    return None  # not a shortened message
                if guard is not None and not guard():
                    return None
                if not self._press_read_more(button, guard):
                    self.last_read_more = "Read more found but could not be pressed"
                    return None
            end = _time.monotonic() + timeout
            while _time.monotonic() < end:
                _time.sleep(0.06)
                if guard is not None and not guard():
                    return None
                now = row.CurrentName or ""
                if now != before and not has_read_more(now):
                    if key is not None:
                        opened[key] = len(now)
                    return now
            now = row.CurrentName or ""
            if now != before:
                if key is not None:
                    opened[key] = len(now)
                return now
            whole_text = self.provider_text(row)
            if len(whole_text) > len(before) + 20:
                if key is not None:
                    opened[key] = len(whole_text)
                return whole_text
            # Some WhatsApp versions keep the row's name as it was and only grow the text inside it.
            try:
                inner = self.descendant_text(row)
            except Exception:
                inner = ""
            inner = inner or self.element_text(row) or ""
            return inner if len(inner) > len(before) + 20 else None
        except Exception as exc:
            self.last_error = f"read more: {exc}"
            return None

    # ------------------------------------------------------------ browse mode
    WEB_FRAMEWORKS = {"Chrome", "Gecko", "MicrosoftEdge"}
    _P_NAME, _P_TYPE, _P_VALUE, _P_HEADING, _P_TOGGLE, _P_EXPAND = 30005, 30003, 30045, 30173, 30086, 30070
    _P_PASSWORD, _P_REQUIRED, _P_LANDMARK, _P_LANDMARK_NAME, _P_FRAMEWORK = 30019, 30025, 30157, 30158, 30024
    _P_VALID = 30103  # IsDataValidForForm: false for aria-invalid fields
    MAX_BROWSE_ELEMENTS = 15000

    def web_document_for_focus(self):
        """(document element, focused element) when focus is inside a web page or web-based app."""
        try:
            el = self.focused_element()
        except Exception:
            return None, None
        if not el:
            return None, None
        try:
            if el.CurrentFrameworkId not in self.WEB_FRAMEWORKS:
                return None, el
        except Exception:
            return None, el
        walker = self._uia.ControlViewWalker
        found = self._web_document_cached(el, walker)
        if found is not None:
            return (found or None), el
        cur, doc, depth = el, None, 0
        self.last_application_role = False
        while cur and depth < 80:
            try:
                if doc is None:
                    # role="application" (VS Code, Google Docs editors, games): the page handles its own keys,
                    # so it must stay in focus mode, as the ARIA specification requires.
                    try:
                        if str(cur.GetCurrentPropertyValue(UIA_ARIA_ROLE) or "").lower() == "application":
                            self.last_application_role = True
                    except Exception:
                        pass
                if cur.CurrentControlType == 50030 and cur.CurrentFrameworkId in self.WEB_FRAMEWORKS:
                    doc = cur  # keep climbing: the outermost web document is the page (iframes are inside)
                cur = walker.GetParentElement(cur)
            except Exception:
                break
            depth += 1
        return doc, el

    def containing_browse_document(self, element=None):
        """Find the enclosing document of a nested document or explicit embedded web application."""
        try:
            cur = element if element is not None else self.focused_element(poll=True)
            if cur is None or cur.CurrentIsPassword:
                return None
            walker = self._uia.ControlViewWalker
            embedded = False
            seen = set()
            for _ in range(80):
                if cur is None:
                    break
                key = self.runtime_key(cur)
                if key in seen:
                    break
                seen.add(key)
                ctype = cur.CurrentControlType
                framework = cur.CurrentFrameworkId
                web = framework in self.WEB_FRAMEWORKS | {"WebView", "MSHTML"}
                if ctype == 50030 and web:
                    if embedded:
                        return cur
                    embedded = True
                elif web:
                    try:
                        role = str(cur.GetCurrentPropertyValue(UIA_ARIA_ROLE) or "").lower()
                    except Exception:
                        role = ""
                    if role in ("application", "iframe", "embed", "object"):
                        embedded = True
                cur = walker.GetParentElement(cur)
        except Exception:
            pass
        return None

    def control_type(self, el: Any) -> Optional[int]:
        try:
            return int(el.CurrentControlType)
        except Exception:
            return None

    def foreground_root(self) -> Any:
        """The window in front, as an automation element (for desktop programs such as Telegram)."""
        try:
            import ctypes
            hwnd = ctypes.windll.user32.GetForegroundWindow()
            return self._uia.ElementFromHandle(hwnd) if hwnd else None
        except Exception:
            return None

    def layout_of(self, root: Any, limit: int = 600) -> List[str]:
        """The layout of a chat screen, without any of its words: one line per part, indented by depth, with its
        kind, ARIA role, live setting, class, whether it takes focus, and how many letters its name has. Used to
        build support for an app (Telegram, Messenger...) from the user's real screen, never reading content."""
        out: List[str] = []
        try:
            cr = self._uia.CreateCacheRequest()
            for pid in (30003, UIA_ARIA_ROLE, 30135, 30012, 30009, 30005, 30001):
                cr.AddProperty(pid)
            cr.TreeScope = 7  # the element, its children and everything below
            top = root.BuildUpdatedCache(cr)
        except Exception as exc:
            return [f"layout unavailable: {type(exc).__name__}"]

        def get(e, pid):
            try:
                return e.GetCachedPropertyValue(pid)
            except Exception:
                return None

        def visit(e, depth):
            if len(out) >= limit:
                return
            name = get(e, 30005) or ""
            rect = get(e, 30001)
            height = int(rect[3]) if rect is not None and len(rect) == 4 else -1
            cls = str(get(e, 30012) or "")[:40]
            out.append(f"{'  ' * min(depth, 30)}{get(e, 30003)} role={get(e, UIA_ARIA_ROLE) or '-'} "
                       f"live={get(e, 30135) or 0} focusable={int(bool(get(e, 30009)))} name={len(str(name))} "
                       f"h={height} class={cls or '-'}")
            try:
                kids = e.GetCachedChildren()
            except Exception:
                kids = None
            for i in range(kids.Length if kids else 0):
                visit(kids.GetElement(i), depth + 1)

        visit(top, 0)
        return out

    def _web_document_cached(self, el: Any, walker: Any):
        """The outermost web document above ``el``, fetching each parent with its control type, framework and
        ARIA role in one call (a UI Automation cache request). The plain walk asks four times per level, which
        cost up to a third of a second per focus change in Claude Desktop. None when the cached walk fails (the
        plain walk runs instead); otherwise the document, or False when there is none."""
        try:
            req = getattr(self, "_doc_walk_request", None)
            if req is None:
                req = self._uia.CreateCacheRequest()
                for pid in (30003, 30024, UIA_ARIA_ROLE):  # ControlType, FrameworkId, AriaRole
                    req.AddProperty(pid)
                self._doc_walk_request = req
            cur = el.BuildUpdatedCache(req)
            doc, depth = None, 0
            self.last_application_role = False
            while cur and depth < 80:
                if doc is None:
                    try:
                        if str(cur.GetCachedPropertyValue(UIA_ARIA_ROLE) or "").lower() == "application":
                            self.last_application_role = True
                    except Exception:
                        pass
                if cur.CachedControlType == 50030 and cur.CachedFrameworkId in self.WEB_FRAMEWORKS:
                    doc = cur
                try:
                    cur = walker.GetParentElementBuildCache(cur, req)
                except Exception:
                    break
                depth += 1
            return doc if doc is not None else False
        except Exception:
            return None

    def live_document_key(self, sender: Any) -> Optional[str]:
        """Resolve a live event's browser document without changing the focus cache."""
        try:
            if sender.CurrentFrameworkId not in self.WEB_FRAMEWORKS:
                return None
            walker = self._uia.ControlViewWalker
            key = ""
            element = sender
            for _ in range(40):
                if not element:
                    break
                if element.CurrentControlType == 50030 and element.CurrentFrameworkId in self.WEB_FRAMEWORKS:
                    key = self.runtime_key(element)
                element = walker.GetParentElement(element)
            return key
        except Exception:
            return ""

    @staticmethod
    def runtime_key(el: Any) -> str:
        try:
            rid = el.GetRuntimeId()
            return ".".join(str(x) for x in rid) if rid else ""
        except Exception:
            return ""

    _ACTION_TYPES = {50000, 50002, 50003, 50005, 50007, 50011, 50013, 50019, 50031}

    @staticmethod
    def _related_label(control: Any, *, cached: bool) -> str:
        try:
            related = (control.GetCachedPropertyValue(30018) if cached
                       else control.GetCurrentPropertyValue(30018))
            if hasattr(related, "CurrentName"):
                return (related.CurrentName or "").strip()
            if hasattr(related, "QueryInterface"):
                from comtypes.gen.UIAutomationClient import IUIAutomationElement  # type: ignore
                return (related.QueryInterface(IUIAutomationElement).CurrentName or "").strip()
        except Exception:
            pass
        return ""

    def _action_ancestor(self, element: Any) -> Any:
        """Check real parentage before treating an image as part of a control."""
        try:
            walker = self._uia.ControlViewWalker
            parent = element
            for _ in range(5):
                parent = walker.GetParentElement(parent)
                if not parent:
                    break
                if parent.CurrentControlType in self._ACTION_TYPES:
                    return parent
                if parent.CurrentControlType in (50030, 50032):
                    break
        except Exception:
            pass
        return None

    line_length = 100  # set from Kasa's settings (browse_line_length)

    def build_browse_buffer(self, doc: Any):
        """Read the whole document once (one cross-process call with a cache request)."""
        from ..reading.browse_buffer import (BrowseBuffer, BrowseItem, BUTTON, CHECKBOX, COMBO, EDIT, GRAPHIC,
                                             HEADING, LANDMARK, LINK, LIST, LIST_ITEM, RADIO, SEPARATOR, SLIDER, SPIN,
                                             TABLE, TEXT, wrap_line)
        line_length = int(getattr(self, "line_length", 100) or 0)
        from ..core.names import fallback_name, generic_control_name
        type_kind = {50020: TEXT, 50005: LINK, 50000: BUTTON, 50031: BUTTON, 50004: EDIT, 50003: COMBO,
                     50002: CHECKBOX, 50013: RADIO, 50008: LIST, 50007: LIST_ITEM, 50006: GRAPHIC, 50036: TABLE,
                     50028: TABLE, 50038: SEPARATOR, 50011: BUTTON, 50019: BUTTON,
                     # <input type="number"> and type="range": left out until 18 December, so the Amount box on
                     # billbenprimehub.com's Add Funds could not be found or typed into in browse mode
                     50016: SPIN, 50015: SLIDER}
        cr = self._uia.CreateCacheRequest()
        for pid in (self._P_NAME, self._P_TYPE, self._P_VALUE, self._P_HEADING, self._P_TOGGLE, self._P_EXPAND,
                    self._P_PASSWORD, self._P_REQUIRED, self._P_LANDMARK, self._P_LANDMARK_NAME, self._P_VALID,
                    30001,  # bounds for adjacent inline prose; separate actions never share a reading line
                    UIA_IS_GRID_ITEM_PATTERN_AVAILABLE, UIA_GRID_ITEM_ROW, UIA_GRID_ITEM_COLUMN,
                    UIA_IS_INVOKE_PATTERN_AVAILABLE, UIA_IS_ANNOTATION_PATTERN_AVAILABLE,
                    30013, UIA_LEGACY_NAME, 30011, 30009, 30018,
                    UIA_SELECTION_ITEM_IS_SELECTED, 30010,
                    UIA_LEGACY_STATE,  # legacy state: "visited" links (u and v in browse mode)
                    UIA_ARIA_ROLE, UIA_ARIA_PROPERTIES):  # "article": the posts of a feed, so adverts can be left out  # is a grid item, its row and column (table navigation)
            cr.AddProperty(pid)
        elements = doc.FindAllBuildCache(4, self._uia.ContentViewCondition, cr)  # 4 = TreeScope_Descendants
        items: List[BrowseItem] = []
        container_text = ""
        container_rect = None
        from ..reading.repeat_text import norm, repeats_container, same_as_before

        def _rect(el):
            if el is None:
                return None
            try:
                r = el.GetCachedPropertyValue(30001)
                return (float(r[0]), float(r[1]), float(r[2]), float(r[3])) if r and len(r) == 4 else None
            except Exception:
                return None

        controls: dict[str, BrowseItem] = {}
        ancestry_budget = 128
        container_heading = False
        pending_control = None
        in_closed_combo = ""  # key of a closed drop-down (<select>): its hidden options follow it in the tree
        combo_budget = 400
        count = min(elements.Length, self.MAX_BROWSE_ELEMENTS) if elements else 0

        def cached(e, pid, types):
            try:
                v = e.GetCachedPropertyValue(pid)
                return _clean_variant(v, types)
            except Exception:
                return None

        from ..apps.wa_actions import call_control_label, is_whatsapp_web_url
        try:
            whatsapp_web = is_whatsapp_web_url(doc.GetCurrentPropertyValue(self._P_VALUE))
        except Exception:
            whatsapp_web = False

        math_box = None  # the screen box of an equation already read: its parts are not items of their own
        table_no, cell = -1, None  # the table cell the following items are in (row, column from 0)
        posts = []
        markers = []  # (position, container): an article, block quote, frame... begins at the next item
        for i in range(count):
            e = elements.GetElement(i)
            ctype = cached(e, self._P_TYPE, (int,)) or 0
            if getattr(self, "skip_sponsored", True) and cached(e, UIA_ARIA_ROLE, (str,)) == "article":
                try:
                    r = e.GetCachedPropertyValue(30001)
                    posts.append((float(r[0]), float(r[1]), float(r[2]), float(r[3])) if r and len(r) == 4 else None)
                except Exception:
                    pass
            if ctype in (50036, 50028):
                table_no, cell = table_no + 1, None
            if cached(e, UIA_IS_GRID_ITEM_PATTERN_AVAILABLE, (bool,)) is True and table_no >= 0:
                r, c = cached(e, UIA_GRID_ITEM_ROW, (int,)), cached(e, UIA_GRID_ITEM_COLUMN, (int,))
                if type(r) is int and type(c) is int and r >= 0 and c >= 0:
                    cell = (table_no, r, c)
            name = (cached(e, self._P_NAME, (str,)) or "").strip()
            level = cached(e, self._P_HEADING, (int,)) or 0
            landmark = cached(e, self._P_LANDMARK, (int,)) or 0
            if landmark:
                lname = cached(e, self._P_LANDMARK_NAME, (str,)) or "landmark"
                items.append(BrowseItem(LANDMARK, f"{name} {lname}".strip(), key=self.runtime_key(e), handle=e,
                                        level=landmark))
            if 80051 <= level <= 80059:
                kind = HEADING
            else:
                kind = type_kind.get(ctype)
            if in_closed_combo:
                # One line for the drop-down, as in NVDA. Chrome puts every option of a closed <select> after it
                # ("MTN - 1.0GB list item" fifteen times on billbenprimehub.com), and Enter on one changed the
                # choice. Leave out what is inside the drop-down; stop at the first thing that is not.
                inside = False
                if combo_budget > 0:
                    combo_budget -= 1
                    try:
                        walker, cur = self._uia.ControlViewWalker, e
                        for _ in range(4):
                            cur = walker.GetParentElement(cur)
                            if not cur:
                                break
                            if self.runtime_key(cur) == in_closed_combo:
                                inside = True
                                break
                    except Exception:
                        inside = False
                if inside:
                    continue
                in_closed_combo = ""
            role = (cached(e, UIA_ARIA_ROLE, (str,)) or "").lower()
            if math_box is not None:
                try:
                    r = e.GetCachedPropertyValue(30001)
                    inside_math = (r and len(r) == 4 and r[0] >= math_box[0] - 1 and r[1] >= math_box[1] - 1
                                   and r[0] + r[2] <= math_box[0] + math_box[2] + 1
                                   and r[1] + r[3] <= math_box[1] + math_box[3] + 1)
                except Exception:
                    inside_math = False
                if inside_math:
                    continue
                math_box = None
            if role == "math":
                from ..core.math_speech import equation_words
                tree = self.math_tree(e)
                words = equation_words(tree) if tree is not None else "math"
                item = BrowseItem(TEXT, words, key=self.runtime_key(e), handle=e, math_tree=tree)
                item.starts.append("math")
                items.append(item)
                try:
                    r = e.GetCachedPropertyValue(30001)
                    math_box = (float(r[0]), float(r[1]), float(r[2]), float(r[3])) if r and len(r) == 4 else None
                except Exception:
                    math_box = None
                continue
            start = _START_ROLES.get(role) or ("frame" if ctype == 50030 and i > 0 else
                                               "tab control" if ctype == 50018 else
                                               "division" if ctype == 50026 else "")  # a div or group (JAWS Z)
            if start:
                markers.append((len(items), start))
            annotation = (cached(e, UIA_IS_ANNOTATION_PATTERN_AVAILABLE, (bool,)) is True
                          or role in ("comment", "mark", "insertion", "deletion", "suggestion"))
            clickable = (cached(e, UIA_IS_INVOKE_PATTERN_AVAILABLE, (bool,)) is True
                         and cached(e, 30010, (bool,)) is not False)
            if kind is None:
                if not (name and (annotation or clickable)) or cached(e, self._P_PASSWORD, (bool,)) is True:
                    continue
                kind = TEXT
            aria = (cached(e, UIA_ARIA_PROPERTIES, (str,)) or "").lower()
            # Opens more when the mouse is over it or it is pressed (menus that drop down): JAWS's semicolon.
            mouse_over = "haspopup=" in aria and "haspopup=false" not in aria
            spelling = "invalid=spelling" in aria or "invalid=grammar" in aria
            flags = [label for label, enabled in (("annotation", annotation), ("clickable", clickable),
                                                   ("mouse over", mouse_over),
                                                   ("spelling error" if "invalid=spelling" in aria else "grammar error",
                                                    spelling)) if enabled]
            if whatsapp_web and kind == BUTTON:
                name = call_control_label(name, cached(e, 30011, (str,)),
                                          cached(e, 30013, (str,)), cached(e, UIA_LEGACY_NAME, (str,)))
            if generic_control_name(name) and ctype in self._ACTION_TYPES | {50004}:
                name = fallback_name(self._related_label(e, cached=True)) or fallback_name(
                    cached(e, 30013, (str,)), cached(e, UIA_LEGACY_NAME, (str,)), cached(e, 30011, (str,))
                )
            if kind == GRAPHIC and not cached(e, 30009, (bool,)) and ancestry_budget:
                ancestry_budget -= 1
                parent = self._action_ancestor(e)
                if parent is not None:
                    owner = controls.get(self.runtime_key(parent))
                    if owner is not None and name and not owner.name:
                        owner.name = name
                    if not name or (owner is not None and name == owner.name):
                        continue
            if (kind == BUTTON and name and pending_control is not None and pending_control.kind == LINK
                    and ancestry_budget):
                # A link wrapped around a button (<a href><button>Log in</button></a>, common on sites built with
                # React, such as netwavesolution.net): one "Log in link", not an empty "link" then "Log in button".
                ancestry_budget -= 1
                parent = self._action_ancestor(e)
                if parent is not None and self.runtime_key(parent) == pending_control.key:
                    pending_control.name = name
                    pending_control = None
                    continue
            if kind == TEXT:
                if pending_control is not None and name and ancestry_budget:
                    ancestry_budget -= 1
                    parent = self._action_ancestor(e)
                    if parent is not None and self.runtime_key(parent) == pending_control.key and "\n" not in name:
                        pending_control.name = name
                        pending_control = None
                        continue
                # Skip text that repeats its link/button/heading/list item ("Home link" then "Home"), or a part of
                # it that the page styles separately ("lowest prices" inside the heading "Buy data at the lowest
                # prices in Ghana", netwavesolution.net): it was read twice.
                if not name or repeats_container(name, container_text, _rect(e), container_rect, container_heading):
                    continue
                if items and items[-1].kind == TEXT and same_as_before(name, _rect(e), items[-1].name,
                                                                       _rect(items[-1].handle)):
                    continue  # the same words at the same place, reported twice by the page
            if kind == LIST_ITEM and len(name) > 150:
                # A long list item (a whole chat answer, a post) names itself with all its text. Read its own
                # paragraphs and lines one by one instead of one long block.
                items.append(BrowseItem(kind, "", key=self.runtime_key(e), handle=e))
                container_text = ""
                continue
            if kind == TEXT and ("\n" in name or "\r" in name or len(name) > line_length > 0):
                # One item per line, and long paragraphs spread over lines of at most line_length
                # characters, as in NVDA, so an arrow key never reads a whole paragraph at once.
                key = self.runtime_key(e)
                index = 0
                for paragraph in name.splitlines():
                    for line_no, line in enumerate(wrap_line(paragraph, line_length)):  # a blank line stays
                        item = BrowseItem(TEXT, line, key=f"{key}#{index}" if index else key, handle=e)
                        if line_no == 0:
                            item.starts.append("paragraph")
                        if index == 0:
                            item.starts.extend(flags)
                            if cell is not None:
                                item.cell, cell = cell, None
                        items.append(item)
                        index += 1
                container_text = ""
                continue
            if kind == LINK and name:
                from ..core.names import link_name
                name = link_name(name)
            if (kind in (LINK, BUTTON, HEADING) and name and items and items[-1].kind == LIST_ITEM
                    and norm(items[-1].name) == norm(name)):
                items[-1].name = ""  # "Home" list item holding the "Home" link: the link says it, once
            item = BrowseItem(kind, name, key=self.runtime_key(e), handle=e)
            item.starts.extend(flags)
            if cell is not None and kind not in (TABLE,):
                item.cell, cell = cell, None  # the first item of each cell carries its position
            if kind == HEADING:
                item.level = level - 80050
            if kind == LIST:
                # "list with 3 items", as NVDA says on entering a list (JAWS: "list of 3 items"): count the list's
                # own items, not those of lists inside it.
                try:
                    found = e.FindAll(2, self._uia.CreatePropertyCondition(30003, 50007))  # children, ListItem
                    item.level = int(found.Length) if found is not None else None
                except Exception:
                    item.level = None
            if kind in (EDIT, COMBO, SPIN, SLIDER):
                item.protected = bool(cached(e, self._P_PASSWORD, (bool,)))
                if not item.protected:
                    item.value = cached(e, self._P_VALUE, (str,))
                if cached(e, self._P_REQUIRED, (bool,)):
                    item.states.append("required")
                if cached(e, self._P_VALID, (bool,)) is False:
                    item.states.append("invalid")
            if kind == LINK and (cached(e, 30096, (int,)) or 0) & 0x800000:  # STATE_SYSTEM_TRAVERSED
                item.states.append("visited")
            if kind in (CHECKBOX, RADIO):
                role = Role.CHECKBOX if kind == CHECKBOX else Role.RADIO
                flags = _check_flags(role, _state_property(e, True, self._P_TOGGLE, (int,)),
                                     _state_property(e, True, UIA_SELECTION_ITEM_IS_SELECTED, (bool,)),
                                     _state_property(e, True, UIA_LEGACY_STATE, (int,)))
                node = AccessibleNode("", "", role, states=(State.CHECKED if flags.get("checked") else State.NONE)
                                      | (State.MIXED if flags.get("mixed") else State.NONE)
                                      | (State.CHECK_UNKNOWN if flags.get("check_unknown") else State.NONE))
                item.states.append(node.check_state_word())
            if kind in (EDIT, COMBO, SPIN, SLIDER, CHECKBOX, RADIO, BUTTON, LINK) and cached(e, 30010, (bool,)) is False:
                item.states.append("disabled")
            if kind in (COMBO, BUTTON, LINK, LIST_ITEM):
                expand = _state_property(e, True, self._P_EXPAND, (int,))
                if expand in (0, 1, 2):
                    item.states.append("collapsed" if expand == 0 else "expanded")
            if kind == BUTTON:
                toggle = _state_property(e, True, self._P_TOGGLE, (int,))
                if toggle in (0, 1):
                    item.states.append("pressed" if toggle == 1 else "not pressed")
            container_text = name if kind in (LINK, BUTTON, HEADING, LIST_ITEM) and len(name) < 600 else ""
            container_rect = _rect(e) if container_text else None
            container_heading = kind == HEADING
            in_closed_combo = item.key if kind == COMBO and "expanded" not in item.states else ""
            items.append(item)
            pending_control = None
            if ctype in self._ACTION_TYPES and item.key:
                controls[item.key] = item
                if not item.name:
                    pending_control = item
        for pos, start in markers:
            if pos < len(items) and start not in items[pos].starts:
                items[pos].starts.append(start)
        if posts:
            from ..reading.browse_buffer import drop_sponsored
            for item in items:
                if item.rect is None and item.handle is not None:
                    try:
                        r = item.handle.GetCachedPropertyValue(30001)
                        item.rect = (float(r[0]), float(r[1]), float(r[2]), float(r[3])) if r and len(r) == 4 else None
                    except Exception:
                        pass
            self.ads_skipped = drop_sponsored(items, posts)
        if line_length:
            from ..reading.browse_buffer import FORM_FIELD_KINDS, group_lines
            rects = {}
            for item in items:
                if item.handle is not None and (item.kind in (TEXT, LINK) or item.kind in FORM_FIELD_KINDS):
                    key = id(item.handle)
                    if key not in rects:
                        try:
                            r = item.handle.GetCachedPropertyValue(30001)
                            rects[key] = (float(r[0]), float(r[1]), float(r[2]), float(r[3])) if r and len(r) == 4 else None
                        except Exception:
                            rects[key] = None
                    item.rect = rects[key]
            group_lines(items, line_length)
        title = ""
        try:
            title = doc.CurrentName or ""
        except Exception:
            pass
        return BrowseBuffer(items, title=title, doc_key=self.runtime_key(doc) + "|" + title)

    def activate(self, item: Any, focus_only: bool = False) -> str:
        """Dispatch at most one action. A provider can raise after changing the screen."""
        el = item.handle
        if el is None:
            return "none"
        try:
            if el.CurrentIsEnabled is False or el.CurrentIsEnabled == 0:
                return "disabled"
        except Exception:
            pass
        if not focus_only:
            from comtypes.gen import UIAutomationClient as UIA  # type: ignore
            patterns = []
            # An explicitly expandable control can use its state-specific action as the first dispatch.
            states = getattr(item, "states", ()) or ()
            if "collapsed" in states or "expanded" in states:
                patterns.append((10005, "IUIAutomationExpandCollapsePattern",
                                 "Expand" if "collapsed" in states else "Collapse", "invoke"))
            patterns.extend((
                    (10015, "IUIAutomationTogglePattern", "Toggle", "toggle"),
                    (10000, "IUIAutomationInvokePattern", "Invoke", "invoke"),
                    (10010, "IUIAutomationSelectionItemPattern", "Select", "select"),
                    (10018, "IUIAutomationLegacyIAccessiblePattern", "DoDefaultAction", "invoke")))
            for pid, iface_name, method, result in patterns:
                try:
                    iface = getattr(UIA, iface_name)
                    pat = el.GetCurrentPattern(pid)
                    if not pat:
                        continue
                    action = pat.QueryInterface(iface)
                    if pid == 10018 and not action.CurrentDefaultAction:
                        continue
                    dispatch = getattr(action, method)
                except Exception:
                    continue  # no action was sent; safe to try another pattern
                try:
                    dispatch()
                    return result
                except Exception:
                    return "unconfirmed"  # may have opened a popup before reporting an error
        try:
            el.SetFocus()
            return "focused"
        except Exception:
            return "failed"

    def scroll_into_view(self, item: Any) -> None:
        """Keep the page scrolled to the browse cursor (shows low-vision users where it is, and makes
        social media feeds load more posts as you read down)."""
        try:
            from comtypes.gen.UIAutomationClient import IUIAutomationScrollItemPattern  # type: ignore
            pat = item.handle.GetCurrentPattern(10017)
            if pat:
                pat.QueryInterface(IUIAutomationScrollItemPattern).ScrollIntoView()
        except Exception:
            pass

    # ---------------------------------------------------------------- events
    def register_events(self, on_focus, on_notification, on_live_region, on_selected=None,
                        on_progress=None, on_invoked=None) -> List[str]:
        """Subscribe to UIA events. Handlers run on UIA's threads and must only queue work.

        on_focus()                                   -> focus moved (Kasa re-reads focus at once)
        on_notification(pid, kind, processing, text) -> an app asked screen readers to announce text
        on_live_region(pid, text, alert, sender)     -> a live region changed
        on_progress(pid, percent, bar_id)            -> a progress bar's value changed (install, download)
        on_invoked(pid)                             -> native control activation, no content
        Returns the list of event types registered (some need newer Windows versions).
        """
        import comtypes  # type: ignore
        from comtypes import COMObject  # type: ignore
        from comtypes.gen import UIAutomationClient as UIA  # type: ignore

        registered: List[str] = []
        root = self._uia.GetRootElement()
        reader = self

        class FocusSink(COMObject):
            _com_interfaces_ = [UIA.IUIAutomationFocusChangedEventHandler]

            def HandleFocusChangedEvent(self, sender):  # noqa: N802 - COM name
                try:
                    # Keep the element the event is about (NVDA/JAWS work from it): some hosts never update
                    # GetFocusedElement (WhatsApp Desktop), but the web page inside still raises the event.
                    el = sender.QueryInterface(UIA.IUIAutomationElement) if sender else None
                    reader._record_focus_event(el)
                except Exception:
                    pass
                try:
                    on_focus()
                except Exception:
                    pass

        class NotificationSink(COMObject):
            _com_interfaces_ = [UIA.IUIAutomationNotificationEventHandler]

            def HandleNotificationEvent(self, sender, kind, processing, display, activity):  # noqa: N802
                try:
                    pid = sender.CurrentProcessId if sender else 0
                    try:
                        on_notification(pid, int(kind), int(processing), str(display or ""), str(activity or ""))
                    except TypeError:
                        on_notification(pid, int(kind), int(processing), str(display or ""))
                except Exception:
                    pass

        class EventSink(COMObject):
            _com_interfaces_ = [UIA.IUIAutomationEventHandler]

            def HandleAutomationEvent(self, sender, event_id):  # noqa: N802
                if event_id == 20009:  # UIA_Invoke_InvokedEventId
                    try:
                        if sender and on_invoked is not None:
                            on_invoked(sender.CurrentProcessId)
                    except Exception:
                        pass
                    return
                if event_id == 20012:  # an item was selected (search suggestions): queue only, read later
                    try:
                        if sender and on_selected is not None:
                            on_selected(sender)
                    except Exception:
                        pass
                    return
                try:
                    if event_id in (20024, 20023) and sender:  # LiveRegionChanged, SystemAlert (role=alert)
                        text = sender.CurrentName or ""
                        if not text:
                            try:
                                text = sender.GetCurrentPropertyValue(UIA_VALUE_VALUE) or ""
                            except Exception:
                                text = ""
                        if not text:
                            # Web pages usually leave the region itself unnamed: read the text inside it.
                            try:
                                found = sender.FindAll(4, reader._uia.CreatePropertyCondition(30003, 50020))
                                parts = []
                                for i in range(min(found.Length if found else 0, 20)):
                                    t = (found.GetElement(i).CurrentName or "").strip()
                                    if t and t not in parts:
                                        parts.append(t)
                                text = " ".join(parts)[:400]
                            except Exception:
                                text = ""
                        on_live_region(sender.CurrentProcessId, str(text), event_id == 20023, sender)
                except Exception:
                    pass

        class ProgressSink(COMObject):
            _com_interfaces_ = [UIA.IUIAutomationPropertyChangedEventHandler]

            def HandlePropertyChangedEvent(self, sender, property_id, new_value):  # noqa: N802
                # Only progress bars, and only the foreground window's, so a slider or a background job stays
                # quiet. The value arrives with the event; min and max are read from the element once.
                try:
                    if on_progress is None or not sender:
                        return
                    if sender.CurrentControlType != 50012:  # UIA_ProgressBarControlTypeId
                        return
                    from .winevents import foreground_window
                    try:
                        if sender.CurrentNativeWindowHandle and foreground_window():
                            import ctypes
                            root = ctypes.windll.user32.GetAncestor(int(sender.CurrentNativeWindowHandle), 2)
                            if root and root != foreground_window():
                                return
                    except Exception:
                        pass
                    value = float(new_value)
                    lo = sender.GetCurrentPropertyValue(30049)  # RangeValue Minimum
                    hi = sender.GetCurrentPropertyValue(30050)  # RangeValue Maximum
                    if not isinstance(lo, (int, float)) or not isinstance(hi, (int, float)) or hi <= lo:
                        return
                    percent = max(0.0, min(100.0, 100.0 * (value - lo) / (hi - lo)))
                    bar_id = reader.runtime_key(sender)
                    on_progress(sender.CurrentProcessId, percent, bar_id)
                except Exception:
                    pass

        self._sinks = [FocusSink(), NotificationSink(), EventSink(), ProgressSink()]
        try:
            self._uia.AddFocusChangedEventHandler(None, self._sinks[0])
            registered.append("focus")
        except Exception:
            pass
        try:
            uia5 = self._uia.QueryInterface(UIA.IUIAutomation5)
            uia5.AddNotificationEventHandler(root, 7, None, self._sinks[1])  # 7 = TreeScope_Subtree
            registered.append("notification")
        except Exception:
            pass
        try:
            self._uia.AddAutomationEventHandler(20024, root, 7, None, self._sinks[2])
            registered.append("live region")
        except Exception:
            pass
        try:
            self._uia.AddAutomationEventHandler(20023, root, 7, None, self._sinks[2])
            registered.append("alerts")
        except Exception:
            pass
        if on_selected is not None:
            try:
                self._uia.AddAutomationEventHandler(20012, root, 7, None, self._sinks[2])
                registered.append("selection")
            except Exception:
                pass
        if on_invoked is not None:
            try:
                self._uia.AddAutomationEventHandler(20009, root, 7, None, self._sinks[2])
                registered.append("invoke")
            except Exception:
                pass
        if on_progress is not None:
            try:
                self._uia.AddPropertyChangedEventHandler(root, 7, None, self._sinks[3], [30047])  # RangeValue Value
                registered.append("progress")
            except Exception:
                pass
        return registered

    def unregister_events(self) -> None:
        try:
            self._uia.RemoveAllEventHandlers()
        except Exception:
            pass

    def visible_text(self, el: Any = None) -> Optional[str]:
        """All visible text of a text control (used to watch terminals for new output)."""
        try:
            from comtypes.gen.UIAutomationClient import IUIAutomationTextPattern  # type: ignore
            el = el or self.focused_element()
            pat = el.GetCurrentPattern(self.TEXT_PATTERN_ID)
            if not pat:
                return None
            ranges = pat.QueryInterface(IUIAutomationTextPattern).GetVisibleRanges()
            return "".join(ranges.GetElement(i).GetText(-1) for i in range(ranges.Length))
        except Exception:
            return None

    @staticmethod
    def _in_data_grid(el: Any) -> bool:
        """GridItem can describe icon layout too; only a real table/data grid counts."""
        try:
            from comtypes.gen.UIAutomationClient import IUIAutomationGridItemPattern
            pattern = el.GetCurrentPattern(UIA_GRID_ITEM_PATTERN)
            if not pattern:
                return False
            grid = pattern.QueryInterface(IUIAutomationGridItemPattern).CurrentContainingGrid
            if not grid or grid.CurrentControlType not in (50028, 50036):
                return False
            role = _state_property(grid, False, UIA_ARIA_ROLE, (str,))
            return (role or "").strip().lower() not in ("presentation", "none", "list", "listbox", "group")
        except Exception:
            return False

    def _table_headers(self, el: Any) -> Dict[str, str]:
        """Column and row header names for a table or grid cell (Excel, Access datasheets, web tables)."""
        out: Dict[str, str] = {}
        try:
            from comtypes.gen.UIAutomationClient import IUIAutomationTableItemPattern  # type: ignore
            pat = el.GetCurrentPattern(UIA_TABLE_ITEM_PATTERN)
            if not pat:
                return out
            ti = pat.QueryInterface(IUIAutomationTableItemPattern)
            for attr, key in (("GetCurrentColumnHeaderItems", "column_header"), ("GetCurrentRowHeaderItems", "row_header")):
                arr = getattr(ti, attr)()
                names = [arr.GetElement(i).CurrentName for i in range(min(arr.Length, 3))] if arr else []
                names = [n for n in names if n]
                if names:
                    out[key] = " ".join(names)
        except Exception:
            pass
        return out

    def wa_message_menu_button(self, message_el: Any):
        """(the button inside a WhatsApp message that opens its menu, or None; the names of its buttons)."""
        from ..apps.wa_actions import is_message_menu_button
        names: List[str] = []
        if message_el is None:
            return None, names
        try:
            found = message_el.FindAll(4, self._uia.CreateOrCondition(
                self._uia.CreatePropertyCondition(30003, 50000),          # button
                self._uia.CreatePropertyCondition(30003, 50011)))         # menu item
            for i in range(min(found.Length if found else 0, 60)):
                e = found.GetElement(i)
                name = (e.CurrentName or "").strip()
                names.append(name[:30])
                if is_message_menu_button(name):
                    return e, names
        except Exception:
            pass
        return None, names

    def press_element(self, el: Any) -> bool:
        """Invoke or default-action a control once; uncertain dispatch must not be repeated."""
        from types import SimpleNamespace
        return self.activate(SimpleNamespace(handle=el)) in ("invoke", "select", "toggle", "unconfirmed")

    @staticmethod
    def _visible_enabled(el: Any) -> bool:
        try:
            return not el.CurrentIsOffscreen and bool(el.CurrentIsEnabled)
        except Exception:
            return False

    def wa_menu_items(self, menu: Any) -> list:
        try:
            cond = self._uia.CreateOrCondition(
                self._uia.CreatePropertyCondition(30003, 50011),
                self._uia.CreatePropertyCondition(30003, 50000))
            items = menu.FindAll(4, cond)
            return [el for i in range(min(items.Length, 80))
                    if (el := items.GetElement(i)) and self._visible_enabled(el)]
        except Exception:
            return []

    def same_or_descendant(self, element: Any, ancestor: Any) -> bool:
        """Verify an actual UIA ancestry path, never names alone."""
        try:
            for _ in range(32):
                if not element:
                    break
                if self._uia.CompareElements(element, ancestor):
                    return True
                element = self._uia.RawViewWalker.GetParentElement(element)
        except Exception:
            pass
        return False

    def wa_open_menus(self) -> list:
        """The WhatsApp menus on screen now (by type or ARIA role) that hold at least one item: where Kasa looks
        for Reply. Empty when none is open."""
        out = []
        try:
            root = self.foreground_root()
            if root is None:
                return out
            uia = self._uia
            menus = root.FindAll(4, uia.CreateOrCondition(uia.CreatePropertyCondition(30003, 50009),
                                                          uia.CreatePropertyCondition(UIA_ARIA_ROLE, "menu")))
            for i in range(min(menus.Length if menus else 0, 40)):
                m = menus.GetElement(i)
                if self._visible_enabled(m) and self.wa_menu_items(m):
                    out.append(m)
        except Exception:
            return []
        return out

    def wa_open_popup(self) -> Any:
        """A menu or panel WhatsApp just opened without moving focus into it: ("Menu" or "Reactions", its first
        item), or None. Menus are found by type or ARIA role; the reaction panel by its emoji buttons."""
        try:
            root = self.foreground_root()
            if root is None:
                return None
            uia = self._uia
            for menu in self.wa_open_menus():
                items = self.wa_menu_items(menu)
                if items:
                    return "Menu", items[0]
            dialogs = root.FindAll(4, uia.CreateOrCondition(uia.CreatePropertyCondition(UIA_ARIA_ROLE, "dialog"),
                                                            uia.CreatePropertyCondition(30003, 50033)))  # pane
            for i in range(dialogs.Length if dialogs else 0):
                d = dialogs.GetElement(i)
                name = (d.CurrentName or "").lower()
                if d.CurrentIsOffscreen:
                    continue
                buttons = d.FindAll(4, uia.CreateAndCondition(uia.CreatePropertyCondition(30003, 50000),
                                                              uia.CreatePropertyCondition(30009, True)))
                n = buttons.Length if buttons else 0
                if 3 <= n <= 60 and ("react" in name or "emoji" in name):
                    return ("Reactions" if "react" in name or "emoji" in name else "Menu"), buttons.GetElement(0)
        except Exception:
            return None
        return None

    def wa_chat_list_row(self, title: str = "") -> Any:
        """The row in WhatsApp's chat list to put focus on after leaving a chat: the chat that is selected (the
        one you left), else the one named like it, else the first chat in the list."""
        from ..apps.chat_rows import in_conversation_pane
        try:
            root = self.foreground_root()
            if root is None:
                return None
            r = root.CurrentBoundingRectangle
            left, width = r.left, r.right - r.left
            focusable = self._uia.CreatePropertyCondition(30009, True)
            found = root.FindAll(4, focusable)
            rows = []
            for i in range(min(found.Length if found else 0, 400)):
                e = found.GetElement(i)
                name = (e.CurrentName or "").strip()
                b = e.CurrentBoundingRectangle
                if (not name or e.CurrentControlType not in (50026, 50007, 50029, 50025)
                        or in_conversation_pane(b.left, left, width) or b.bottom - b.top < 30):
                    continue
                rows.append((e, name, b.top))
            if not rows:
                return None
            for e, name, _ in rows:
                try:
                    if e.GetCurrentPropertyValue(30079):  # SelectionItem.IsSelected: the chat you were in
                        return e
                except Exception:
                    pass
            if title:
                for e, name, _ in rows:
                    if name.lower().startswith(title.lower()):
                        return e
            return min(rows, key=lambda x: x[2])[0]
        except Exception:
            return None

    def select_native(self, start_el: Any, end_el: Any) -> bool:
        """Select on the page itself from the start of one element to the end of another (UIA text ranges)."""
        try:
            from comtypes.gen.UIAutomationClient import IUIAutomationTextPattern  # type: ignore
            doc, _ = self.web_document_for_focus()
            if doc is None or start_el is None or end_el is None:
                return False
            tp = doc.GetCurrentPattern(10014).QueryInterface(IUIAutomationTextPattern)  # TextPattern
            rng = tp.RangeFromChild(start_el)
            end = tp.RangeFromChild(end_el)
            rng.MoveEndpointByRange(1, end, 1)  # End to End
            rng.Select()
            return True
        except Exception:
            return False

    def math_tree(self, el: Any):
        """Snapshot an exposed MathML tree with a finite traversal budget."""
        from ..core.math_speech import MathNode
        walker = self._uia.RawViewWalker
        budget = [300]
        incomplete = [False]

        def build(e, depth=0):
            budget[0] -= 1
            try:
                role = (e.GetCurrentPropertyValue(UIA_ARIA_ROLE) or "") or (e.CurrentLocalizedControlType or "")
                node = MathNode(str(role), (e.CurrentName or "").strip())
            except Exception:
                incomplete[0] = True
                return MathNode("row")
            if depth < 25 and budget[0] > 0:
                try:
                    child = walker.GetFirstChildElement(e)
                    while child and budget[0] > 0:
                        node.children.append(build(child, depth + 1))
                        child = walker.GetNextSiblingElement(child)
                    if child:
                        incomplete[0] = True
                except Exception:
                    incomplete[0] = True
            else:
                incomplete[0] = True
            if node.children and node.name and kind_is_row(node.role):
                node.name = ""
            return node

        def kind_is_row(role):
            from ..core.math_speech import kind_of
            return kind_of(role) == "row"

        try:
            root = build(el)
            from ..core.math_speech import speak
            label = (el.CurrentName or "").strip()
            if not speak(root) and label:
                root = MathNode("math", label)
            root.incomplete = incomplete[0]
            return root
        except Exception:
            return None

    def math_words(self, el: Any) -> str:
        from ..core.math_speech import equation_words
        tree = self.math_tree(el)
        return equation_words(tree) if tree is not None else "math"

    def _count_position(self, el: Any):
        """(position, count) among the items of the same kind in the item's own list, as NVDA works it out when a
        program does not say. None, None for lists over 500 items (no slow announcements in big folders)."""
        try:
            parent = self._uia.ControlViewWalker.GetParentElement(el)
            if not parent:
                return None, None
            items = parent.FindAll(2, self._uia.CreatePropertyCondition(30003, el.CurrentControlType))
            n = items.Length if items else 0
            if n < 2 or n > 500:
                return None, None
            for i in range(n):
                if self._uia.CompareElements(items.GetElement(i), el):
                    return i + 1, n
        except Exception:
            pass
        return None, None

    def list_view_columns(self, el: Any) -> List[Tuple[str, str]]:
        """(header, text) of each column of a list view row (File Explorer details, Outlook, Task Manager)."""
        from ..core.list_columns import pair_columns
        if el is None:
            return []
        row = el
        try:
            walker = self._uia.ControlViewWalker
            # Focus can be on a cell inside the row: the row is the list item that holds it.
            for _ in range(3):
                if row.CurrentControlType in (50007, 50029):  # list item, data item
                    break
                parent = walker.GetParentElement(row)
                if not parent:
                    row = el
                    break
                row = parent
            cells, child = [], walker.GetFirstChildElement(row)
            while child and len(cells) < 20:
                headers = self._table_headers(child).get("column_header", "")
                text = (child.CurrentName or "").strip()
                if not text:
                    try:
                        text = (child.GetCurrentPropertyValue(self._P_VALUE) or "").strip()
                    except Exception:
                        text = ""
                cells.append((headers, text))
                child = walker.GetNextSiblingElement(child)
            header_names: List[str] = []
            if not any(h for h, _ in cells):
                lst = walker.GetParentElement(row)
                header = lst.FindFirst(4, self._uia.CreatePropertyCondition(30003, 50034)) if lst else None  # Header
                items = header.FindAll(2, self._uia.CreatePropertyCondition(30003, 50035)) if header else None
                header_names = [items.GetElement(i).CurrentName or "" for i in range(items.Length)] if items else []
            return pair_columns(cells, header_names, (row.CurrentName or "").strip())
        except Exception:
            return []

    def recorder_controls(self, root, control_types) -> dict:
        """Return a bounded, focusable list; no invocation, OCR guesses or off-screen controls."""
        conditions = [self._uia.CreatePropertyCondition(30003, kind) for kind in control_types]
        cond = conditions[0]
        for other in conditions[1:]:
            cond = self._uia.CreateOrCondition(cond, other)
        found = root.FindAll(4, cond)
        controls = {}
        for index in range(min(found.Length if found else 0, 120)):
            try:
                element = found.GetElement(index)
                if not element.CurrentIsEnabled or element.CurrentIsOffscreen or not element.CurrentIsKeyboardFocusable:
                    continue
                node = self.element_to_node(element)
                if node.is_protected:
                    label = "Protected field"
                else:
                    label = node.to_summary() if node.name else f"Unnamed {node.role.value}"
                controls[f"{len(controls) + 1}. {label}"] = element
                if len(controls) >= 60:
                    break
            except Exception:
                continue  # one stale element must not hide all the other controls
        return controls

    def dialog_snapshot(self, previous_key=None, max_lines: int = 8, *, focused=None):
        """Identify the nearest native dialog, even a WinUI pane, and read its text once on entry."""
        try:
            import time
            from .winevents import foreground_window
            el = focused if focused is not None else self.focused_element()
            walker = self._uia.ControlViewWalker
            cur, dialog = el, None
            start = time.monotonic()
            req = getattr(self, "_dialog_walk_request", None)
            cached = False
            try:
                if req is None:
                    req = self._uia.CreateCacheRequest()
                    req.AddProperty(UIA_CLASS_NAME)
                    req.AddProperty(UIA_IS_DIALOG)
                    self._dialog_walk_request = req
                cur = el.BuildUpdatedCache(req)
                cached = bool(cur)
                if not cached:
                    cur = el
            except Exception:
                cur = el
            for _ in range(20):
                if not cur or time.monotonic() - start > 0.10:
                    break
                # Fetch class and dialog state together for each ancestor.
                # The older current-property route remains available for providers
                # that cannot build a cache.
                if cached:
                    try:
                        cls = cur.CachedClassName
                        is_dialog = _state_property(cur, True, UIA_IS_DIALOG, (bool,))
                        if not isinstance(cls, str):
                            raise ValueError("unavailable cached class")
                    except Exception:
                        cached = False
                if not cached:
                    cls = cur.CurrentClassName
                    is_dialog = _state_property(cur, False, UIA_IS_DIALOG, (bool,))
                if cls == "#32770" or is_dialog is True:
                    dialog = cur
                    break
                if cached:
                    try:
                        cur = walker.GetParentElementBuildCache(cur, req)
                        continue
                    except Exception:
                        cached = False
                cur = walker.GetParentElement(cur)
            if dialog is None:
                return None, ""
            key = (foreground_window(), self.runtime_key(dialog))
            # Some native dialogs expose their instructions a moment after focus arrives.
            # Retry an empty snapshot on at most two subsequent focus events, but never
            # repeat successfully read text or continuously scan an intentionally empty dialog.
            if key[1] and key == previous_key and key == getattr(self, "_dialog_scan_key", None):
                if self._dialog_scan_read or self._dialog_scan_attempts >= 3:
                    return key, ""
            else:
                self._dialog_scan_key = key
                self._dialog_scan_attempts = 0
                self._dialog_scan_read = False
            self._dialog_scan_attempts += 1
            cond = self._uia.CreatePropertyCondition(30003, 50020)
            texts = dialog.FindAll(4, cond)
            focused_name = el.CurrentName or ""
            lines: List[str] = []
            for i in range(min(texts.Length if texts else 0, 40)):
                try:
                    item = texts.GetElement(i)
                    if item.CurrentIsOffscreen or item.CurrentIsPassword:
                        continue
                    name = (item.CurrentName or "").strip()
                except Exception:
                    continue
                if name and name != focused_name and name not in lines:
                    lines.append(name)
                if len(lines) >= max_lines:
                    break
            words = " ".join(lines)[:600]
            self._dialog_scan_read = bool(words)
            return key, words
        except Exception:
            return None, ""

    def dialog_text(self, max_lines: int = 8) -> str:
        return self.dialog_snapshot(max_lines=max_lines)[1]

    TEXT_PATTERN_ID = 10014
    UNIT_CHARACTER, UNIT_WORD, UNIT_LINE = 0, 2, 3

    def read_caret(self, unit: int) -> Optional[str]:
        """Text at the caret of the focused control (character, word or line), or None if not exposed.

        Returns None for password fields: their contents are never read.
        """
        self.last_caret_pictures = []
        try:
            el = self.focused_element()
            if el is None or el.CurrentIsPassword:
                return None
            rng = self._editing_caret_range(el)
            if not rng:
                return None
            rng.ExpandToEnclosingUnit(unit)
            return self._with_objects(rng, rng.GetText(-1), el)
        except Exception as exc:
            self.last_error = f"caret read failed: {exc}"
            return None

    def char_before_caret(self) -> Optional[str]:
        """The one character just before the caret (what Backspace would delete), or None. Never in password
        fields."""
        try:
            el = self.focused_element()
            if el is None or el.CurrentIsPassword:
                return None
            rng = self._editing_caret_range(el)
            if not rng:
                return None
            before = rng.Clone()
            before.MoveEndpointByRange(1, before, 0)          # end := start (the caret)
            before.MoveEndpointByUnit(0, 0, -1)               # start one character back
            text = before.GetText(2)
            return text[-1:] if text else None
        except Exception:
            return None

    # ------------------------------------------------------------- review cursor in text (NVDA numpad 7 to 3)
    def reset_review_position(self) -> None:
        self._review_range = self._review_key = None

    def review_point(self, element: Any) -> Optional[Tuple[int, int]]:
        """Screen point of the currently reviewed character, if the provider exposes it."""
        try:
            if element is None or element.CurrentIsPassword or self.runtime_key(element) != getattr(self, "_review_key", None):
                return None
            point = self._review_range.Clone()
            point.ExpandToEnclosingUnit(0)
            boxes = point.GetBoundingRectangles()
            for i in range(0, len(boxes) - 3, 4):
                x, y, width, height = boxes[i:i+4]
                if width > 0 and height > 0:
                    return int(x + width / 2), int(y + height / 2)
        except Exception:
            pass
        return None

    def route_caret_to_review(self, element: Any) -> bool:
        """Select the collapsed review point only if the same non-protected control has system focus."""
        try:
            focused = self.focused_element()
            if focused is None or focused.CurrentIsPassword or element is None:
                return False
            key = self.runtime_key(element)
            if key != self.runtime_key(focused) or key != getattr(self, "_review_key", None):
                return False
            point = getattr(self, "_review_range", None)
            if point is None:
                return False
            point = point.Clone()
            point.MoveEndpointByRange(1, point, 0)
            point.Select()
            return True
        except Exception:
            return False

    def review_text(self, unit: int, step: int = 0, edge: str = "", element: Any = None) -> Optional[str]:
        """Move the review cursor in the focused text, never the caret, and return the unit it lands on.
        unit: 0 character, 2 word, 3 line. edge: "top", "bottom", "start" or "end" (of the line).
        Returns "" at the edge of the text, None when there is no text here (or it is a password)."""
        from comtypes.gen.UIAutomationClient import IUIAutomationTextPattern  # type: ignore
        el = element if element is not None else self.focused_element()
        try:
            if el is None or el.CurrentIsPassword:
                return None
            pat = el.GetCurrentPattern(self.TEXT_PATTERN_ID)
            if not pat:
                return None
            pat = pat.QueryInterface(IUIAutomationTextPattern)
            key = self.runtime_key(el)
            rng = getattr(self, "_review_range", None)
            if rng is None or getattr(self, "_review_key", None) != key:
                rng = self._active_caret_range(el)
                if not rng:
                    try:
                        sel = pat.GetSelection()
                    except Exception:
                        sel = None
                    rng = sel.GetElement(0).Clone() if sel and sel.Length else pat.DocumentRange.Clone()
                rng.MoveEndpointByRange(1, rng, 0)  # a point: where the caret is
                self._review_range, self._review_key = rng, key
            if edge in ("top", "bottom"):
                rng = pat.DocumentRange.Clone()
                rng.MoveEndpointByRange(1 if edge == "top" else 0, rng, 0 if edge == "top" else 1)
                if edge == "bottom":
                    rng.Move(0, -1)  # onto the last character, inside the last line
                self._review_range = rng
            elif edge in ("start", "end"):
                line = rng.Clone()
                line.ExpandToEnclosingUnit(3)
                rng = line.Clone()
                if edge == "start":
                    rng.MoveEndpointByRange(1, rng, 0)
                else:
                    rng.MoveEndpointByRange(0, rng, 1)
                    rng.Move(0, -1)
                self._review_range = rng
                unit = 0
            elif step:
                moved = rng.Move(unit, step)
                if not moved:
                    return ""
            rng.MoveEndpointByRange(1, rng, 0)  # keep review position collapsed even when provider expands Move
            shown = rng.Clone()
            shown.ExpandToEnclosingUnit(unit)
            return shown.GetText(400)
        except Exception as exc:
            self.last_error = f"review: {exc}"
            return None

    def text_from_review(self, el: Any, max_chars: int = 60000) -> Optional[str]:
        """Read the navigator object's text from its independent review range."""
        try:
            if el is None or el.CurrentIsPassword:
                return None
            from comtypes.gen.UIAutomationClient import IUIAutomationTextPattern
            if self.review_text(0, element=el) is None:
                return None
            point = getattr(self, "_review_range", None)
            if point is None or getattr(self, "_review_key", None) != self.runtime_key(el):
                return None
            pat = el.GetCurrentPattern(self.TEXT_PATTERN_ID).QueryInterface(IUIAutomationTextPattern)
            rng = point.Clone()
            rng.MoveEndpointByRange(1, pat.DocumentRange, 1)
            return rng.GetText(max_chars)
        except Exception:
            return None

    def review_sentence(self, step: int) -> Optional[str]:
        """Review the sentence at the text review cursor, or move by a sentence.
        TextPattern has no sentence unit, so use the provider's paragraph and local sentence boundaries."""
        try:
            from ..reading.reading_tools import sentence_spans, sentence_index
            if self.review_text(0) is None:
                return None
            point = self._review_range.Clone()
            paragraph = point.Clone()
            paragraph.ExpandToEnclosingUnit(4)
            prefix = paragraph.Clone()
            prefix.MoveEndpointByRange(1, point, 0)
            pos = len(prefix.GetText(100001))
            text = paragraph.GetText(100001)
            if len(text) > 100000:
                return "Paragraph too long for sentence review."
            spans = sentence_spans(text)
            target = sentence_index(spans, pos) + step
            while not 0 <= target < len(spans):
                if not step:
                    return "blank"
                if not paragraph.Move(4, step):
                    return "Top." if step < 0 else "Bottom."
                text = paragraph.GetText(100001)
                if len(text) > 100000:
                    return "Paragraph too long for sentence review."
                spans = sentence_spans(text)
                target = 0 if step > 0 else len(spans) - 1
            start, end = spans[target]
            if step:
                point = paragraph.Clone()
                point.MoveEndpointByRange(1, point, 0)
                point.Move(0, start)
                point.MoveEndpointByRange(1, point, 0)
                self._review_range = point
            return text[start:end]
        except Exception as exc:
            self.last_error = f"sentence review: {exc}"
            return None

    def navigator_review_range(self, operation: str, element: Any = None) -> Tuple[str, Optional[str]]:
        """NVDA-style review mark and selection on the currently focused TextPattern.
        COM ranges are held only on the focus thread and never used against a different control."""
        try:
            from comtypes.gen.UIAutomationClient import IUIAutomationTextPattern
            focused = self.focused_element()
            el = element if element is not None else focused
            if el is None or el.CurrentIsPassword or focused is None or focused.CurrentIsPassword:
                return "No review text here.", None
            key = self.runtime_key(el)
            focus_key = self.runtime_key(focused)
            pat = el.GetCurrentPattern(self.TEXT_PATTERN_ID)
            if not pat:
                return "This control does not expose review text.", None
            pat = pat.QueryInterface(IUIAutomationTextPattern)
            point = getattr(self, "_review_range", None)
            if point is None or getattr(self, "_review_key", None) != key:
                point = self._active_caret_range(el)
                if not point:
                    selection = pat.GetSelection()
                    point = selection.GetElement(0).Clone() if selection and selection.Length else pat.DocumentRange.Clone()
                point.MoveEndpointByRange(1, point, 0)
                self._review_range, self._review_key = point, key
            point = point.Clone()
            point.MoveEndpointByRange(1, point, 0)
            if operation == "mark":
                self._navigator_range_mark = (key, point, focus_key)
                self._navigator_range_selected = None
                return "Start marked.", None
            if operation in ("selection_start", "selection_end"):
                ranges = pat.GetSelection()
                if not ranges or not ranges.Length:
                    return "Nothing selected.", None
                rng = ranges.GetElement(ranges.Length - 1 if operation == "selection_end" else 0).Clone()
                if rng.CompareEndpoints(0, rng, 1) == 0:
                    return "Nothing selected.", None
                if operation == "selection_end":
                    rng.MoveEndpointByRange(0, rng, 1)
                    rng.Move(0, -1)
                    rng.MoveEndpointByRange(1, rng, 0)
                else:
                    rng.MoveEndpointByRange(1, rng, 0)
                self._review_range = rng
                shown = rng.Clone()
                shown.ExpandToEnclosingUnit(0)
                return shown.GetText(8) or "blank", None
            mark = getattr(self, "_navigator_range_mark", None)
            if not mark or mark[0] != key or mark[2] != focus_key:
                return "No start marked in this control.", None
            if operation == "marked_start":
                self._review_range = mark[1].Clone()
                self._navigator_range_selected = None
                shown = self._review_range.Clone()
                shown.ExpandToEnclosingUnit(0)
                return shown.GetText(8) or "blank", None
            if operation != "select_copy":
                return "", None
            prior = getattr(self, "_navigator_range_selected", None)
            if prior and prior[0] == key and point.CompareEndpoints(0, prior[1], 0) == 0:
                # Read from the saved native range, not whichever selection now has focus.
                text = prior[2].GetText(1000001)
                current = self.focused_element()
                if current is None or current.CurrentIsPassword or self.runtime_key(current) != focus_key or el.CurrentIsPassword:
                    return "Focus changed. Nothing copied.", None
                if len(text) > 1000000:
                    return "Selection too long to copy in one operation.", None
                return "", text
            start, end = (mark[1], point) if mark[1].CompareEndpoints(0, point, 0) <= 0 else (point, mark[1])
            selected = start.Clone()
            selected.MoveEndpointByRange(1, end, 0)
            selected.MoveEndpointByUnit(1, 0, 1)  # include the character at the review endpoint
            self._navigator_range_selected = (key, point.Clone(), selected.Clone())
            try:
                if key != focus_key:
                    raise RuntimeError("Nonfocused object: keep review range only")
                selected.Select()
                prefix = "Text selected."
            except Exception:
                prefix = "Review range marked; native selection is unavailable."
            return prefix + " Press again to copy.", None
        except Exception as exc:
            self.last_error = f"review range: {exc}"
            return "This control could not provide the requested review range.", None

    def caret_location(self, review: bool = False) -> Optional[str]:
        """Line and column of the caret (NVDA+Numpad Delete), or of the review cursor (with Shift)."""
        from comtypes.gen.UIAutomationClient import IUIAutomationTextPattern  # type: ignore
        el = getattr(self, "last_focus_el", None) or self.focused_element()
        try:
            if el is None or el.CurrentIsPassword:
                return None
            pat = el.GetCurrentPattern(self.TEXT_PATTERN_ID)
            if not pat:
                return None
            pat = pat.QueryInterface(IUIAutomationTextPattern)
            if review and getattr(self, "_review_range", None) is not None and \
                    getattr(self, "_review_key", None) == self.runtime_key(el):
                point = self._review_range
            else:
                point = self._active_caret_range(el)
            if not point:
                return None
            before = pat.DocumentRange.Clone()
            before.MoveEndpointByRange(1, point, 0)  # from the start of the text to the caret
            return line_and_column(before.GetText(500000))
        except Exception as exc:
            self.last_error = f"caret location: {exc}"
            return None

    def status_bar_text(self) -> Optional[str]:
        """The status bar of the window in front (NVDA+End): its own name or the names of its parts."""
        root = self.foreground_root()
        if root is None:
            return None
        try:
            bar = root.FindFirst(4, self._uia.CreatePropertyCondition(30003, 50017))  # ControlType StatusBar
            if not bar:
                return None
            parts = [bar.CurrentName or ""]
            kids = bar.FindAll(2, self._uia.TrueCondition)
            for i in range(min(kids.Length if kids else 0, 20)):
                name = (kids.GetElement(i).CurrentName or "").strip()
                if name and name not in parts:
                    parts.append(name)
            return ", ".join(p for p in parts if p.strip())
        except Exception:
            return None

    def link_destination(self, el: Any) -> Optional[str]:
        """Where a link goes (NVDA+K): browsers give a link's address as its value."""
        try:
            cur = el
            for _ in range(4):
                if cur is None:
                    break
                if cur.CurrentControlType == 50005:
                    value = cur.GetCurrentPropertyValue(30045)  # Value
                    return value if isinstance(value, str) and value else None
                cur = self._uia.ControlViewWalker.GetParentElement(cur)
        except Exception:
            pass
        return None

    def shortcut_key(self, el: Any) -> str:
        """The item's shortcut and access keys (NVDA shift+numpad 2, JAWS shift+numpad 5)."""
        try:
            keys = [el.GetCurrentPropertyValue(pid) for pid in (30006, 30007)]  # AcceleratorKey, AccessKey
            return ", ".join(k for k in keys if isinstance(k, str) and k.strip())
        except Exception:
            return ""

    def address_bar_text(self) -> Optional[str]:
        """The address in the browser in front (JAWS Insert+A): the edit box named like an address bar."""
        root = self.foreground_root()
        if root is None:
            return None
        try:
            edits = root.FindAll(4, self._uia.CreatePropertyCondition(30003, 50004))
            for i in range(min(edits.Length if edits else 0, 40)):
                e = edits.GetElement(i)
                name = (e.CurrentName or "").lower()
                if "address" in name or "search or enter" in name or "url" in name:
                    value = e.GetCurrentPropertyValue(30045)
                    return value if isinstance(value, str) else ""
        except Exception:
            pass
        return None

    def default_button(self) -> Optional[str]:
        """The default button of the dialog in front (JAWS Insert+E): the one Enter presses."""
        root = self.foreground_root()
        if root is None:
            return None
        try:
            buttons = root.FindAll(4, self._uia.CreatePropertyCondition(30003, 50000))
            for i in range(min(buttons.Length if buttons else 0, 60)):
                b = buttons.GetElement(i)
                state = b.GetCurrentPropertyValue(30096)  # legacy state
                if isinstance(state, int) and state & 0x100:  # STATE_SYSTEM_DEFAULT
                    return b.CurrentName or "unlabelled button"
        except Exception:
            pass
        return None

    def set_focus_to(self, el: Any) -> bool:
        try:
            el.SetFocus()
            return True
        except Exception:
            return False

    def text_around_caret(self, which: str) -> Optional[str]:
        """'paragraph' at the caret, or the line 'to' or 'from' the caret (JAWS say to cursor, say from cursor)."""
        el = getattr(self, "last_focus_el", None) or self.focused_element()
        try:
            if el is None or el.CurrentIsPassword:
                return None
            caret = self._active_caret_range(el)
            if not caret:
                return None
            caret.MoveEndpointByRange(1, caret, 0)
            rng = caret.Clone()
            rng.ExpandToEnclosingUnit(4 if which == "paragraph" else 3)
            if which == "to":
                rng.MoveEndpointByRange(1, caret, 0)
            elif which == "from":
                rng.MoveEndpointByRange(0, caret, 0)
            return rng.GetText(2000)
        except Exception:
            return None

    def text_before_caret(self, count: int = 40) -> Optional[str]:
        """Up to ``count`` characters just before the caret, or None (never in password fields). Compared before
        and after Backspace, it tells which letters were deleted even when Kasa had not looked beforehand."""
        try:
            el = self.focused_element()
            if el is None or el.CurrentIsPassword:
                return None
            rng = self._editing_caret_range(el)
            if not rng:
                return None
            before = rng.Clone()
            before.MoveEndpointByRange(1, before, 0)
            before.MoveEndpointByUnit(0, 0, -count)
            return before.GetText(count + 2) or ""
        except Exception:
            return None

    def read_selection(self) -> Optional[str]:
        """Read the app selection, where an empty string is a valid collapsed selection."""
        from ..core.typing_echo import SELECTION_LIMIT
        try:
            el = self.focused_element()
            if el is None or el.CurrentIsPassword:
                return None
            from comtypes.gen.UIAutomationClient import IUIAutomationTextPattern  # type: ignore
            pat = el.GetCurrentPattern(self.TEXT_PATTERN_ID)
            if not pat:
                return None
            ranges = pat.QueryInterface(IUIAutomationTextPattern).GetSelection()
            if not ranges or not ranges.Length:
                return ""
            # Some documents provide multiple disjoint ranges. Preserve separation and bound the read.
            parts, remaining = [], SELECTION_LIMIT + 1
            for i in range(min(ranges.Length, SELECTION_LIMIT + 1)):
                if remaining <= 0:
                    break
                part = ranges.GetElement(i).GetText(remaining)
                if part:
                    parts.append(part)
                    remaining -= len(part) + 1
            return "\n".join(parts)[:SELECTION_LIMIT + 1]
        except Exception:
            return None

    def _editing_caret_range(self, el: Any) -> Any:
        """Use TextPattern2 first, then a collapsed TextPattern1 selection as the caret."""
        if el is None or el.CurrentIsPassword:
            return None
        caret = self._active_caret_range(el)
        if caret:
            return caret
        try:
            from comtypes.gen.UIAutomationClient import IUIAutomationTextPattern
            pattern = el.GetCurrentPattern(self.TEXT_PATTERN_ID)
            if pattern:
                ranges = pattern.QueryInterface(IUIAutomationTextPattern).GetSelection()
                if ranges and ranges.Length == 1:
                    rng = ranges.GetElement(0)
                    if rng.CompareEndpoints(0, rng, 1) == 0:
                        return rng.Clone()
        except Exception:
            pass
        return None

    @staticmethod
    def _active_caret_range(el: Any) -> Any:
        try:
            from comtypes.gen.UIAutomationClient import IUIAutomationTextPattern2  # type: ignore
            pattern = el.GetCurrentPattern(10024)
            if pattern:
                caret, active = pattern.QueryInterface(IUIAutomationTextPattern2).GetCaretRange()
                if active and caret:
                    return caret.Clone()
        except Exception:
            pass
        return None

    def colour_at_caret(self, element=None) -> str:
        """Read text colours from the provider, not a screenshot or guessed HTML style."""
        from ..reading.colours import describe_colours
        try:
            el = element if element is not None else self.focused_element(poll=True)
            if el is None or el.CurrentIsPassword:
                return ""
            rng = self._editing_caret_range(el)
            if rng is None:
                return ""
            rng.ExpandToEnclosingUnit(0)
            def attr(aid):
                try:
                    return rng.GetAttributeValue(aid)
                except Exception:
                    return None
            return describe_colours(attr(40008), attr(40001))
        except Exception:
            return ""

    def virtual_control_text(self, element=None, limit=16000) -> str:
        """Read the selected control only; do not traverse its descendants for arbitrary text."""
        try:
            el = element if element is not None else self.focused_element(poll=True)
            if el is None or el.CurrentIsPassword:
                return ""
            node = self.element_to_node(el)
            if node.is_protected or node.role == Role.PASSWORD_EDIT:
                return ""
            # TextPattern, when supplied, provides the control's document, not just the current line.
            try:
                from comtypes.gen.UIAutomationClient import IUIAutomationTextPattern
                pat = el.GetCurrentPattern(self.TEXT_PATTERN_ID)
                if pat:
                    text = pat.QueryInterface(IUIAutomationTextPattern).DocumentRange.GetText(limit + 1)
                    if text and text.strip():
                        return text[:limit] + (f"\nText limited to the first {limit} characters." if len(text) > limit else "")
            except Exception:
                pass
            return node.to_summary()[:limit]
        except Exception:
            return ""

    def formatting_at_caret(self) -> Optional[str]:
        """Kasa+F: the formatting where the caret is (font, size, bold, italic, underline, style, alignment)."""
        from comtypes.gen.UIAutomationClient import IUIAutomationTextPattern  # type: ignore
        try:
            el = self.focused_element(poll=True)
            if el is None or el.CurrentIsPassword:
                return None
            pat = el.GetCurrentPattern(self.TEXT_PATTERN_ID)
            if not pat:
                return None
            pat = pat.QueryInterface(IUIAutomationTextPattern)
            sel = pat.GetSelection()
            if not sel or not sel.Length:
                return None
            rng = sel.GetElement(0).Clone()
            rng.ExpandToEnclosingUnit(0)  # the character at the caret
        except Exception:
            return None

        def attr(aid):
            try:
                v = rng.GetAttributeValue(aid)
            except Exception:
                return None
            return v if isinstance(v, (str, int, float, bool)) else None  # "mixed" and "not supported" skipped
        from ..reading.formatting import describe
        return describe(font=attr(40005), size=attr(40006), weight=attr(40007), italic=attr(40014),
                        underline=attr(40024), style=attr(40034), align=attr(40009), strike=attr(40021))

    def _with_objects(self, rng: Any, text: Optional[str], el: Any = None) -> Optional[str]:
        """Pictures and charts inside the text read as words, not as "blank" (see reading/embedded.py).
        self.last_caret_pictures keeps (name, (left, top, width, height)) for pictures to describe."""
        from ..reading.embedded import KINDS, has_objects, merge
        self.last_caret_pictures = []
        objects = []
        try:
            kids = rng.GetChildren()
            for i in range(min(kids.Length, 12)):
                k = kids.GetElement(i)
                kind = KINDS.get(k.CurrentControlType)
                if kind is None:
                    continue
                name = (k.CurrentName or "").strip()
                r = k.CurrentBoundingRectangle
                objects.append((name, kind))
                if kind == "graphic":
                    self.last_caret_pictures.append((name, (r.left, r.top, r.right - r.left, r.bottom - r.top)))
        except Exception:
            pass
        blank = not (text or "").strip(" \r\n\t\x0b\x0c")
        if not objects and (has_objects(text) or blank):
            objects = self._word_objects(el)  # Word: pictures it does not give to UI Automation
        if not objects and not has_objects(text):
            return text
        if not self.last_caret_pictures or any(r is None for _, r in self.last_caret_pictures):
            box = self._range_box(rng)  # Word's own pictures: the line on screen is the picture
            named = [n for n, r in self.last_caret_pictures if r is not None]
            self.last_caret_pictures = [(n, r) for n, r in self.last_caret_pictures if r is not None]
            if box is not None and not named:
                self.last_caret_pictures.append((objects[0][0] if objects else "", box))
        return merge(text, objects)

    @staticmethod
    def _range_box(rng: Any):
        try:
            v = list(rng.GetBoundingRectangles() or ())
        except Exception:
            return None
        if len(v) < 4:
            return None
        rects = [v[i:i + 4] for i in range(0, len(v) - 3, 4)]
        left = min(r[0] for r in rects)
        top = min(r[1] for r in rects)
        right = max(r[0] + r[2] for r in rects)
        bottom = max(r[1] + r[3] for r in rects)
        return (int(left), int(top), int(right - left), int(bottom - top))

    def _word_objects(self, el: Any) -> list:
        """Word only: pictures in the paragraph at the cursor, with their alternative text, through Word itself."""
        try:
            if el is None or (el.CurrentClassName or "") != "_WwG":
                return []
            from ..enterprise.office_com import word_pictures_here
            found = word_pictures_here()
        except Exception:
            return []
        self.last_caret_pictures += [(name, None) for name, kind in found if kind == "graphic"]
        return list(found)

    # Everything element_to_node reads, fetched in ONE cross-process call (NVDA/JAWS do the same). Dozens of
    # separate calls into a busy program (Explorer during Windows+D, a chat app) made Kasa and the program slow.
    NODE_PROPS = (30005, 30003, 30013, 30010, 30019, 30008, 30001, 30006, 30007, 30026, 30004, 30012, 30024,
                  30011, 30002, UIA_VALUE_VALUE, UIA_VALUE_IS_READONLY, UIA_TOGGLE_STATE, UIA_EXPAND_COLLAPSE_STATE,
                  UIA_SELECTION_ITEM_IS_SELECTED, UIA_IS_REQUIRED_FOR_FORM, UIA_IS_DIALOG, UIA_HEADING_LEVEL,
                  UIA_POSITION_IN_SET, UIA_SIZE_OF_SET, UIA_IS_GRID_ITEM_PATTERN_AVAILABLE,
                  UIA_GRID_ITEM_ROW, UIA_GRID_ITEM_COLUMN, UIA_LEVEL,
                  UIA_LEGACY_STATE, UIA_LEGACY_NAME, UIA_LEGACY_ROLE,
                  UIA_RANGE_VALUE, UIA_RANGE_MINIMUM, UIA_RANGE_MAXIMUM)

    def _node_cache_request(self):
        cr = getattr(self, "_node_cr", None)
        if cr is None:
            cr = self._uia.CreateCacheRequest()
            for pid in self.NODE_PROPS:
                try:
                    cr.AddProperty(pid)
                except Exception:
                    pass
            self._node_cr = cr
        return cr

    def _in_whatsapp_web_document(self, element: Any) -> bool:
        from ..apps.wa_actions import is_whatsapp_web_url
        try:
            walker = self._uia.ControlViewWalker
            for _ in range(32):
                if not element:
                    break
                if element.CurrentControlType == 50030:
                    return is_whatsapp_web_url(element.GetCurrentPropertyValue(self._P_VALUE))
                element = walker.GetParentElement(element)
        except Exception:
            pass
        return False

    def element_to_node(self, el: Any) -> AccessibleNode:
        raw: Dict[str, Any] = {}
        cached = False
        try:
            el = el.BuildUpdatedCache(self._node_cache_request())
            cached = True
        except Exception:
            pass

        def prop(pid: int, expected: tuple) -> Any:
            try:
                v = el.GetCachedPropertyValue(pid) if cached else el.GetCurrentPropertyValue(pid)
                return _clean_variant(v, expected)
            except Exception:
                return None

        def text(pid: int) -> str:
            return prop(pid, (str,)) or ""

        pid_proc = prop(30002, (int,)) or 0
        try:
            rid = el.GetRuntimeId()
            raw["runtime_id"] = ".".join(str(x) for x in rid) if rid else f"pid{pid_proc}-{id(el)}"
        except Exception:
            raw["runtime_id"] = f"anon-{id(el)}"
        raw["name"] = text(30005)
        raw["control_type_id"] = prop(30003, (int,)) or 0
        raw["class_name"] = text(30012)
        raw["framework_id"] = text(30024)
        raw["is_password"] = bool(prop(30019, (bool,)))
        native_button = not raw["is_password"] and _is_native_button(raw["class_name"], raw["framework_id"])
        legacy_role_used = False
        legacy_state = None
        if native_button:
            control_type = _native_button_type(raw["control_type_id"],
                                               _state_property(el, cached, UIA_LEGACY_ROLE, (int,)))
            legacy_role_used = control_type != raw["control_type_id"]
            raw["control_type_id"] = control_type
            legacy_state = _state_property(el, cached, UIA_LEGACY_STATE, (int,))
        raw["description"] = text(30013)
        fg_pid = foreground_process_id()
        raw["app_name"] = process_name(fg_pid or pid_proc) if (fg_pid or pid_proc) else ""
        raw["window_title"] = foreground_window_title()
        raw["automation_id"] = text(30011)
        from ..apps.sound_recorder import is_sound_recorder, recorder_label
        from ..core.names import generic_control_name, fallback_name, native_mnemonic_label
        if is_sound_recorder(raw["app_name"], raw["window_title"]):
            raw["name"] = recorder_label(raw["name"], raw["automation_id"])
        from ..apps.whatsapp import is_whatsapp
        if raw["control_type_id"] in (50000, 50011, 50031):
            from ..apps.wa_actions import call_control_label
            label = call_control_label(raw["name"], raw["automation_id"],
                                       raw["description"], text(UIA_LEGACY_NAME))
            if label != raw["name"] and (is_whatsapp(raw["app_name"]) or
                    (text(30024) in self.WEB_FRAMEWORKS and self._in_whatsapp_web_document(el))):
                raw["name"] = label
        actionable = raw["control_type_id"] in self._ACTION_TYPES | {50004, 50015, 50016, 50031}
        legacy_name_used = False
        if native_button and actionable and generic_control_name(raw["name"]):
            label = fallback_name("", text(UIA_LEGACY_NAME))
            if label:
                raw["name"] = label
                legacy_name_used = True
        if (actionable and generic_control_name(raw["name"])) or (
                not raw["name"].strip() and raw["control_type_id"] not in self.HOST_CONTROL_TYPES):
            # A control with no name (Office ribbon buttons, some apps' icons): its tooltip, the older
            # accessibility name, or a readable automation id, as NVDA and JAWS fall back to them.
            related = self._related_label(el, cached=False) if actionable else ""
            raw["name"] = fallback_name(related, "") or fallback_name(
                raw["description"], text(UIA_LEGACY_NAME), raw["automation_id"])
        if native_button and raw["control_type_id"] in (50000, 50002, 50013, 50031):
            raw["name"] = native_mnemonic_label(raw["name"], text(30007))
        enabled = prop(30010, (bool,))
        raw["disabled"] = enabled is False or bool(native_button and type(legacy_state) is int
                                                   and legacy_state & 0x01)
        raw["focused"] = bool(prop(30008, (bool,)))

        value = prop(UIA_VALUE_VALUE, (str,))
        if value is not None and not raw["is_password"]:
            raw["value"] = value
        if raw["control_type_id"] in (50012, 50015, 50016) and not raw["is_password"] and not raw.get("value"):
            raw["value"] = range_value_text(
                _state_property(el, cached, UIA_RANGE_VALUE, (int, float)),
                _state_property(el, cached, UIA_RANGE_MINIMUM, (int, float)),
                _state_property(el, cached, UIA_RANGE_MAXIMUM, (int, float)),
                progress=raw["control_type_id"] == 50012)
        raw["readonly"] = bool(prop(UIA_VALUE_IS_READONLY, (bool,))) and raw["control_type_id"] == 50004
        role = UIA_CONTROL_TYPE_MAP.get(raw["control_type_id"], Role.UNKNOWN)
        toggle = _state_property(el, cached, UIA_TOGGLE_STATE, (int,))
        selection = _state_property(el, cached, UIA_SELECTION_ITEM_IS_SELECTED, (bool,))
        if role in (Role.CHECKBOX, Role.RADIO):
            raw.update(_check_flags(role, toggle, selection,
                                    legacy_state if native_button else
                                    _state_property(el, cached, UIA_LEGACY_STATE, (int,))))
        else:
            raw.update(_check_flags(role, toggle, selection, None))
        ec = _state_property(el, cached, UIA_EXPAND_COLLAPSE_STATE, (int,))
        if ec == 0:
            raw["collapsed"] = True
        elif ec in (1, 2):
            raw["expanded"] = True
        raw["selected"] = selection is True
        raw["required"] = bool(prop(UIA_IS_REQUIRED_FOR_FORM, (bool,)))
        raw["is_dialog"] = bool(prop(UIA_IS_DIALOG, (bool,)))
        level = prop(UIA_HEADING_LEVEL, (int,))
        if level and 80051 <= level <= 80059:
            raw["role"] = Role.HEADING.value
            raw["heading_level"] = level - 80050
        pos, size = prop(UIA_POSITION_IN_SET, (int,)), prop(UIA_SIZE_OF_SET, (int,))
        # Windows Settings and other XAML apps report -1 for "no position": "-1 of -1" was read after every item.
        pos, size = (pos if pos and pos > 0 else 0), (size if size and size > 0 else 0)
        if not (pos and size) and prop(30003, (int,)) in (50007, 50011):  # a list or menu item with no position
            pos, size = self._count_position(el)  # Kasa's own lists (Windows Forms) say none: "Speech, 2 of 14"
        if pos and size and pos <= size:
            raw["position_in_set"], raw["set_size"] = pos, size
        # Unsupported numeric UIA properties default to zero; zero is also a real
        # first-cell coordinate. Require actual GridItem support and a semantic table.
        if _state_property(el, cached, UIA_IS_GRID_ITEM_PATTERN_AVAILABLE, (bool,)) is True:
            row = _state_property(el, cached, UIA_GRID_ITEM_ROW, (int,))
            col = _state_property(el, cached, UIA_GRID_ITEM_COLUMN, (int,))
            if row is not None and col is not None and row >= 0 and col >= 0 and self._in_data_grid(el):
                raw.update(grid_row=row, grid_column=col, grid_is_table=True)
                raw.update(self._table_headers(el))
        rect = prop(30001, (tuple, list))
        if rect and len(rect) == 4:
            raw.update(left=int(rect[0]), top=int(rect[1]), width=int(rect[2]), height=int(rect[3]))

        raw["accelerator_key"] = text(30006)
        raw["access_key"] = text(30007)
        raw["item_status"] = text(30026)
        raw["localized_role"] = text(30004)
        lvl = prop(UIA_LEVEL, (int,))
        if lvl:
            raw["tree_level"] = lvl
        node = self.adapter.normalize_from_raw(raw, SemanticOrigin.UIA)
        if legacy_role_used:
            node.property_origins["role"] = SemanticOrigin.MSAA
        if legacy_name_used:
            node.property_origins["name"] = SemanticOrigin.MSAA
        if level and 80051 <= level <= 80059:
            node.role = Role.HEADING
        from ..core.terminals import is_console_text
        if is_console_text(raw.get("class_name") or "", foreground_window_class(), node.role.value):
            node.role = Role.TERMINAL  # PowerShell, Command Prompt, WSL: in Windows Terminal or the classic console
        from ..core.office_roles import fix_role
        fix_role(node, raw.get("class_name") or "")
        return node


# ----------------------------------------------------------------- win32 helpers
def foreground_window_class() -> str:  # pragma: no cover - Windows only
    if sys.platform != "win32":
        return ""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.GetForegroundWindow.restype = wintypes.HWND
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ""
    cls = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(hwnd, cls, 64)
    return cls.value


def process_name(pid: int) -> str:  # pragma: no cover - Windows only
    if sys.platform != "win32" or not pid:
        return ""
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.QueryFullProcessImageNameW.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)
    ]
    h = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(1024)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            name = buf.value.rsplit("\\", 1)[-1]
            return name[:-4] if name.lower().endswith(".exe") else name
        return ""
    finally:
        kernel32.CloseHandle(h)


def foreground_process_id() -> int:  # pragma: no cover - Windows only
    if sys.platform != "win32":
        return 0
    import ctypes
    from ctypes import wintypes
    from .winevents import foreground_window
    u32 = ctypes.WinDLL("user32")
    pid = wintypes.DWORD()
    u32.GetWindowThreadProcessId(wintypes.HWND(foreground_window()), ctypes.byref(pid))
    return pid.value  # a WebView2 window in front counts as its host app's window (see foreground_window)


#: Windows Terminal draws with TermControl; the classic console (conhost) is ConsoleWindowClass.
TERMINAL_CLASSES = ("ConsoleWindowClass", "TermControl", "WindowsTerminal.TermControl")

PLACE_NAMES = {"Progman": "Desktop", "WorkerW": "Desktop", "Shell_TrayWnd": "Taskbar",
               "Shell_SecondaryTrayWnd": "Taskbar"}


def foreground_window_title() -> str:  # pragma: no cover - Windows only
    if sys.platform != "win32":
        return ""
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    from .winevents import foreground_window
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    hwnd = wintypes.HWND(foreground_window())
    if not hwnd:
        return ""
    cls = ctypes.create_unicode_buffer(64)
    user32.GetClassNameW(hwnd, cls, 64)
    place = PLACE_NAMES.get(cls.value)
    if place:
        return place  # "Program Manager" means nothing to a user: say where they are
    n = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(n + 1)
    user32.GetWindowTextW(hwnd, buf, n + 1)
    return buf.value
