"""Which terminals Kasa can read, and how.

* Windows Terminal and the classic console (PowerShell, Command Prompt, WSL) expose their text: Kasa reads new
  output, and arrows read the command line, as NVDA does.
* VS Code, Cursor and other Electron or WebView apps report terminal output from a helper process (the renderer),
  not the window's own process. Those reports belong to the program in front and must be read.
* Some terminals expose no text at all (Git Bash's mintty, PuTTY, KiTTY, Alacritty, WezTerm, ConEmu, MobaXterm).
  Kasa reads them with screen recognition (OCR), switched on by itself while you are in one.

Plain logic, tested on any computer; the Windows side supplies process names.
"""
from __future__ import annotations

from typing import Optional

# Programs whose terminal window has no readable text for screen readers (process names, lower case, no .exe).
NO_TEXT_TERMINALS = {
    "mintty": "Git Bash",
    "putty": "PuTTY",
    "kitty": "KiTTY",
    "alacritty": "Alacritty",
    "wezterm-gui": "WezTerm",
    "conemu": "ConEmu",
    "conemu64": "ConEmu",
    "mobaxterm": "MobaXterm",
}

# Engines that draw for another program: their reports belong to the program in front.
from .browser_tabs import WEB_ENGINES as HELPER_ENGINES  # every browser, and WebView2


def no_text_terminal(app_name: str) -> Optional[str]:
    """The friendly name of a terminal with no readable text, or None."""
    return NO_TEXT_TERMINALS.get((app_name or "").lower())


def terminal_tip(app_name: str) -> str:
    """Said once per session the first time you enter such a terminal."""
    friendly = no_text_terminal(app_name) or app_name
    tip = (f"{friendly} shows no readable text, so Kasa reads new text in it with screen recognition. "
           f"Kasa plus Alt plus Up reviews earlier lines.")
    if friendly == "Git Bash":
        tip += " For full support, open Git Bash inside Windows Terminal."
    return tip


def belongs_to_foreground(source_process: str, foreground_process: str) -> bool:
    """True when a report (live region, notification) from ``source_process`` belongs to the program in front.

    Electron apps such as VS Code and Cursor run their pages, terminals included, in renderer processes with the
    same program name as the window but a different process id; browsers and WebView apps use helper engines."""
    src = (source_process or "").lower()
    fg = (foreground_process or "").lower()
    if not src or not fg:
        return False
    if src == fg:
        return True  # VS Code, Cursor, Slack, Discord: a renderer of the same program
    return src in HELPER_ENGINES and fg in HELPER_ENGINES  # a browser's helper while a browser is in front


# The classic console (PowerShell, Command Prompt, WSL in their own window): its text area often reports no class
# name of its own; the window does. Windows Terminal's text is found by "TermControl", never by its window class,
# because its settings page and command palette have ordinary edit boxes.
CONSOLE_WINDOW_CLASSES = {"ConsoleWindowClass"}
_TEXT_AREA_ROLES = {"document", "edit", "pane", "unknown", "text"}


def is_console_text(element_class: str, window_class: str, role: str) -> bool:
    """True for the text area of a classic console window."""
    if element_class in ("ConsoleWindowClass", "TermControl", "WindowsTerminal.TermControl"):
        return True
    return window_class in CONSOLE_WINDOW_CLASSES and (role or "").casefold() in _TEXT_AREA_ROLES
