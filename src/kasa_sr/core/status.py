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


def _query_networks(*, hotspot: bool = False):
    """Read Windows' own connection profiles, optionally with local tethering status."""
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
"""
    if hotspot:
        # Use the OS's actual tethering state, not an adapter name. Unsupported
        # devices, no upstream profile or denied WinRT access leave it unknown.
        script += r"""
$state = $null
try {
  $ni = [Windows.Networking.Connectivity.NetworkInformation,Windows.Networking.Connectivity,ContentType=WindowsRuntime]
  $profile = $ni::GetInternetConnectionProfile()
  if ($null -ne $profile) {
    $tm = [Windows.Networking.NetworkOperators.NetworkOperatorTetheringManager,Windows.Networking.NetworkOperators,ContentType=WindowsRuntime]
    $manager = $tm::CreateFromConnectionProfile($profile)
    $state = [string]$manager.TetheringOperationalState
  }
} catch {}
ConvertTo-Json -InputObject @{profiles=$result; hotspot=$state} -Compress
"""
    else:
        script += "ConvertTo-Json -InputObject $result -Compress\n"
    try:
        exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                           "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
        result = subprocess.run([exe, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", script],
                                capture_output=True, timeout=4, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                                check=True, encoding="utf-8", errors="replace")
        return json.loads(result.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def read_networks() -> Optional[list[Network]]:
    """Manual status command: read active profiles without launching another probe."""
    return parse_network_profiles(_query_networks())


@dataclass(frozen=True)
class NetworkSnapshot:
    profiles: tuple[Network, ...]
    hotspot: Optional[bool] = None


def read_network_snapshot() -> Optional[NetworkSnapshot]:
    raw = _query_networks(hotspot=True)
    if not isinstance(raw, dict):
        return None
    profiles = parse_network_profiles(raw.get("profiles"))
    if profiles is None:
        return None
    state = {"on": True, "off": False}.get(str(raw.get("hotspot", "")).casefold())
    return NetworkSnapshot(tuple(profiles), state)


class NetworkWatcher:
    """Announce confirmed profile and internet changes; failed queries are not outages."""

    def __init__(self):
        self._profiles = None
        self._internet = None
        self._hotspot = None

    @staticmethod
    def _key(profile):
        return profile.kind.casefold(), profile.name.casefold()

    def update(self, snapshot: Optional[NetworkSnapshot]) -> Optional[str]:
        if snapshot is None:
            return None
        current = {self._key(p): p for p in snapshot.profiles}
        # Aggregate connectivity: disconnecting Wi-Fi while Ethernet still has
        # internet must not be announced as total internet loss.
        values = [p.internet for p in snapshot.profiles]
        internet = True if True in values else None if None in values else False
        words = []
        if self._profiles is not None:
            for key in sorted(self._profiles.keys() - current.keys()):
                p = self._profiles[key]
                words.append(f"{p.kind} disconnected from {p.name}.")
            for key in sorted(current.keys() - self._profiles.keys()):
                p = current[key]
                words.append(f"{p.kind} connected to {p.name}.")
            if internet is not None and self._internet is not None and internet != self._internet:
                words.append("Internet connection restored." if internet else "Internet connection lost.")
        if snapshot.hotspot is not None:
            if self._hotspot is not None and snapshot.hotspot != self._hotspot:
                words.append("Mobile hotspot on." if snapshot.hotspot else "Mobile hotspot off.")
            self._hotspot = snapshot.hotspot
        self._profiles = current
        if internet is not None:
            self._internet = internet
        return " ".join(words) or None
