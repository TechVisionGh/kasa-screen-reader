"""Known native remote-session clients; never infer remote controls from pixels."""
from pathlib import PureWindowsPath

_REMOTE_CLIENTS = {
    "mstsc": "Remote Desktop",
    "msrdc": "Remote Desktop",
    "wfica32": "Citrix",
    "wfcrun32": "Citrix",
    "vmware-view": "Horizon",
    "vmware-remotemks": "VMware remote console",
}


def remote_client_name(process: str) -> str:
    """Return a known client family from an executable basename, not a window title."""
    name = PureWindowsPath(str(process or "")).name.casefold()
    if name.endswith(".exe"):
        name = name[:-4]
    return _REMOTE_CLIENTS.get(name, "")
