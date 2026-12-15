"""Social and chat apps beyond WhatsApp: Telegram, Messenger, Facebook, Instagram, X and TikTok, as desktop
apps or in a browser. Which one is in front, from the program and the window title."""
from __future__ import annotations

import re
from typing import Optional

#: Desktop programs (process names, lower case).
PROCESSES = {"telegram": "telegram", "unigram": "telegram", "ayugram": "telegram", "kotatogram": "telegram",
             "messenger": "messenger", "instagram": "instagram", "tiktok": "tiktok", "x": "x", "facebook": "facebook"}
#: Words in a browser tab's title. X titles end "/ X"; Messenger's chats say "Messenger".
TITLES = (
    ("telegram", re.compile(r"\btelegram\b", re.IGNORECASE)),
    ("messenger", re.compile(r"\bmessenger\b", re.IGNORECASE)),
    ("instagram", re.compile(r"\binstagram\b", re.IGNORECASE)),
    ("tiktok", re.compile(r"\btik ?tok\b", re.IGNORECASE)),
    ("facebook", re.compile(r"\bfacebook\b", re.IGNORECASE)),
    ("x", re.compile(r"(?:^|\s)/ X$|\(\d+\) .* / X$")),
)
BROWSERS = {"chrome", "msedge", "firefox", "brave", "opera", "vivaldi", "kasabrowser"}


def which_app(process: str, title: str) -> Optional[str]:
    """'telegram', 'messenger', 'instagram', 'tiktok', 'facebook', 'x', or None."""
    proc = (process or "").lower().removesuffix(".exe")
    if proc in PROCESSES:
        return PROCESSES[proc]
    if proc in BROWSERS or proc.startswith("msedgewebview"):
        for app, pattern in TITLES:
            if pattern.search(title or ""):
                return app
    return None
