"""While one of Kasa's own boxes is open, speech stays in that box, as NVDA and JAWS do with a dialog.

Windows sometimes leaves the desktop, the taskbar or the window behind in front for a moment after a box
opens. Arrow keys then went there and Kasa read desktop icons instead of the box's choices. Anything outside
the box is not read; Kasa brings the box back to the front instead."""
from __future__ import annotations

BOX_HOSTS = ("powershell", "powershell.exe", "pwsh", "pwsh.exe")


def outside_box(box_title: str, window_title: str, app_name: str) -> bool:
    """True when focus is somewhere other than the open Kasa box called ``box_title``."""
    if not box_title:
        return False
    if (window_title or "").strip() == box_title.strip():
        return False
    return (app_name or "").lower() not in BOX_HOSTS or bool(window_title)


def box_intro(title: str, message: str, choices=None) -> str:
    """What is said when the box opens: its name, that it is a dialog, its question, and how many choices."""
    words = f"{title} dialog. {message.strip()}"
    if choices:
        words += f" {len(choices)} choices. Up and down arrows to choose, Enter to confirm, Escape to cancel."
    return words
