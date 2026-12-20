"""Say the time and the battery level in one short sentence (Kasa+Shift+T)."""
from __future__ import annotations

import sys
from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass
class Battery:
    percent: Optional[int]  # None when Windows does not know
    on_power: Optional[bool]  # plugged in
    charging: bool = False
    has_battery: bool = True


def read_battery() -> Optional[Battery]:
    """The battery state from Windows, or None where it cannot be read."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes

        class SYSTEM_POWER_STATUS(ctypes.Structure):
            _fields_ = [("ACLineStatus", ctypes.c_ubyte), ("BatteryFlag", ctypes.c_ubyte),
                        ("BatteryLifePercent", ctypes.c_ubyte), ("SystemStatusFlag", ctypes.c_ubyte),
                        ("BatteryLifeTime", ctypes.c_ulong), ("BatteryFullLifeTime", ctypes.c_ulong)]

        st = SYSTEM_POWER_STATUS()
        if not ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(st)):
            return None
        flag = st.BatteryFlag
        return Battery(
            percent=int(st.BatteryLifePercent) if 0 <= st.BatteryLifePercent <= 100 else None,
            on_power={0: False, 1: True}.get(st.ACLineStatus),
            charging=bool(flag != 255 and flag & 8),
            has_battery=not (flag != 255 and flag & 128),
        )
    except Exception:
        return None


MULTI_PRESS_S = 0.5  # NVDA's default multiPressTimeout (500 ms); JAWS uses about the same


def clock_press_is_repeat(previous: "float | None", now: float) -> bool:
    """True when this time key press follows the previous one within half a second (it then says the date)."""
    return previous is not None and 0 <= now - previous <= MULTI_PRESS_S


def describe_time(now: datetime) -> str:
    hour = now.hour % 12 or 12
    part = "in the morning" if now.hour < 12 else "in the afternoon" if now.hour < 17 else (
        "in the evening" if now.hour < 21 else "at night")
    return f"{hour}:{now.minute:02d} {part}, {now.strftime('%A')} {now.day} {now.strftime('%B')}"


def describe_battery(b: Optional[Battery]) -> str:
    if b is None:
        return "Battery level not known."
    if not b.has_battery:
        return "No battery: running on mains power."
    level = f"Battery {b.percent} percent" if b.percent is not None else "Battery level not known"
    if b.charging:
        return level + ", charging."
    if b.on_power:
        return level + ", plugged in."
    if b.on_power is False:
        return level + ", on battery."
    return level + "."


def current_time() -> str:
    return describe_time(datetime.now())


def time_and_battery(now: Optional[datetime] = None, battery: Optional[Battery] = None,
                     read=read_battery) -> str:
    now = now or datetime.now()
    if battery is None:
        battery = read()
    return f"{describe_time(now)}. {describe_battery(battery)}"


@dataclass(frozen=True)
class Network:
    name: str
    kind: str
    internet: Optional[bool]


def parse_network_profiles(raw) -> Optional[list[Network]]:
    """Normalize Windows connection profiles; never guess Internet from a Wi-Fi association."""
    if not isinstance(raw, list):
        return None
    profiles = []
    for obj in raw:
        if not isinstance(obj, dict):
            return None
        states = {str(obj.get(k, "")).lower() for k in ("ipv4", "ipv6")}
        if states == {"disconnected"}:
            continue
        known = {"disconnected", "notraffic", "subnet", "localnetwork"}
        internet = True if "internet" in states else False if states <= known else None
        kind = {6: "Ethernet", 71: "Wi-Fi", 243: "Mobile broadband", 244: "Mobile broadband",
                131: "Tunnel or VPN", 23: "Point-to-point connection", 117: "Ethernet"}.get(obj.get("type") if type(obj.get("type")) is int else None)
        if kind is None:
            kind = "Network"
        name = " ".join(str(obj.get("name") or obj.get("alias") or "Unnamed connection").split())[:120]
        profiles.append(Network(name, kind, internet))
    return profiles


def describe_networks(profiles: Optional[list[Network]]) -> str:
    if profiles is None:
        return "Network status unavailable."
    if not profiles:
        return "No active network connection reported by Windows. No internet connection reported."
    words = []
    for p in profiles[:5]:
        suffix = ("Internet available" if p.internet is True else
                  "no internet access reported" if p.internet is False else "internet status unknown")
        words.append(f"{p.kind}, connected to {p.name}, {suffix}.")
    if len(profiles) > 5:
        words.append(f"{len(profiles)-5} additional network connections.")
    return " ".join(words)


def read_networks() -> Optional[list[Network]]:
    """Query Windows' own NCSI status and active network profile names; no external probes."""
    if sys.platform != "win32":
        return None
    import json
    import os
    import subprocess
    # No localized command-output parsing, no user inputs in the command and no extra libraries.
    script = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$profiles = @(Get-NetConnectionProfile -ErrorAction Stop)
$adapters = @{}
# .NET enumerates adapter types locally, without a second slow CIM query.
try {
  foreach ($adapter in [Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces()) {
    $ip = $adapter.GetIPProperties()
    $kind = [int]$adapter.NetworkInterfaceType
    try { $adapters[[int]($ip.GetIPv4Properties().Index)] = $kind } catch {}
    try { $adapters[[int]($ip.GetIPv6Properties().Index)] = $kind } catch {}
  }
} catch {}
$result = @($profiles | ForEach-Object {
  @{name=[string]$_.Name; alias=[string]$_.InterfaceAlias; type=$adapters[[int]$_.InterfaceIndex];
    ipv4=[string]$_.IPv4Connectivity; ipv6=[string]$_.IPv6Connectivity}
})
ConvertTo-Json -InputObject $result -Compress
"""
    try:
        exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                           "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
        result = subprocess.run([exe, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", script],
                                capture_output=True, timeout=4, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                                check=True, encoding="utf-8", errors="replace")
        return parse_network_profiles(json.loads(result.stdout))
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
