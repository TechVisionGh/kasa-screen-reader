"""Office names things oddly through UI Automation; say them the way people know them.

Found by driving Excel and PowerPoint with Kasa running (December 2026 test):
* an Excel cell (XLSpreadsheetCell) came through as a "row";
* PowerPoint's slide placeholders ("Title Placeholder 1") came through as an "image";
* the sheet window (EXCEL6) and Office's empty panes came through as a nameless "region" on every Tab, Enter
  and Escape, and Excel's hidden typing box as an "edit" the moment you typed into a cell."""
from __future__ import annotations

from .models import Role

OFFICE_APPS = {"excel", "winword", "powerpnt", "outlook", "msaccess", "onenote"}


def fix_role(node, class_name: str) -> None:
    app = (node.app_name or "").lower().removesuffix(".exe")
    if class_name == "XLSpreadsheetCell":
        node.role = Role.CELL
    elif app == "powerpnt" and node.role == Role.IMAGE and "placeholder" in (node.name or "").lower():
        node.role, node.localized_role = Role.UNKNOWN, "placeholder"


def is_noise(node, typed_recently: bool) -> bool:
    """Focus stops in Office that only add noise: nothing is said for them, as JAWS keeps quiet there."""
    app = (node.app_name or "").lower().removesuffix(".exe")
    if app not in OFFICE_APPS:
        return False
    if node.role in (Role.REGION, Role.UNKNOWN) and not (node.name or "").strip() and not node.value:
        return True  # an empty pane or the sheet window itself
    if app == "excel" and node.role == Role.EDIT and not (node.class_name or "") and typed_recently:
        return True  # Excel's typing box for the cell you just started typing in: your typing is echoed
    return False
