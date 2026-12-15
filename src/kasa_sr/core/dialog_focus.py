"""While one of Kasa's own boxes is open, speech stays in that box, as NVDA and JAWS do with a dialog.

Windows sometimes leaves the desktop, the taskbar or the window behind in front for a moment after a box
opens. Arrow keys then went there and Kasa read desktop icons instead of the box's choices. Anything outside
the box is not read; Kasa brings the box back to the front instead."""
from __future__ import annotations

BOX_HOSTS = ("powershell", "powershell.exe", "pwsh", "pwsh.exe")


#: Windows' own prompts that can appear over a Kasa box: pulling the box back over them hid the question and
#: fought it for 20 seconds (15 December, opening the camera).
SYSTEM_PROMPTS = frozenset({"shellexperiencehost", "consent", "credentialuibroker", "lockapp"})


def outside_box(box_title: str, window_title: str, app_name: str) -> bool:
    """True when focus is somewhere other than the open Kasa box called ``box_title``."""
    if not box_title:
        return False
    if (window_title or "").strip() == box_title.strip():
        return False
    if (app_name or "").lower() in SYSTEM_PROMPTS:
        return False  # Windows asking something (camera or microphone permission): let it be read and answered
    return (app_name or "").lower() not in BOX_HOSTS or bool(window_title)


def box_intro(title: str, message: str, choices=None) -> str:
    """What is said when the box opens: its name, that it is a dialog, its question, and how many choices."""
    words = f"{title} dialog. {message.strip()}"
    if choices:
        words += f" {len(choices)} choices. Up and down arrows to choose, Enter to confirm, Escape to cancel."
    return words
