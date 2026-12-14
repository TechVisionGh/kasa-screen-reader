"""Check reachability only when the user asks for an online search."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
from urllib.parse import urlencode
from urllib.request import Request, urlopen

_SEARCH_ENDPOINT = "https://www.bing.com/search"


def search_url(query: str) -> str:
    return f"{_SEARCH_ENDPOINT}?{urlencode({'q': query})}"


def search_reachable() -> bool:
    try:
        # The search terms are sent only when the browser opens the results.
        with urlopen(Request("https://www.bing.com/", method="HEAD"), timeout=3) as response:
            return response.status < 400 and (response.url or "").startswith("https://www.bing.com/")
    except OSError:
        return False


def open_search(query: str) -> None:
    url = search_url(query)
    browser = Path(sys.executable).with_name("Browser") / "KasaBrowser.exe"
    if getattr(sys, "frozen", False) and browser.is_file():
        subprocess.Popen([str(browser), url])
    else:
        os.startfile(url)
