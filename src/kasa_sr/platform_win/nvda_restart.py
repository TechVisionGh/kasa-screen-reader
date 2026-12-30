"""Explicit, reversible repair for NVDA's legacy Windows desktop-transition auto-start.

Microsoft's AT registration documentation describes PassiveAutoStartBehavior=1 as
sign-in-only auto-start, instead of the legacy behavior that can restart an AT
after UAC or unlock. NVDA may have no value (the legacy default). Never change
its Configuration lists, secure-desktop support, executable, or running processes.
This machine-wide compatibility option must be chosen by the user.
"""
from __future__ import annotations

from dataclasses import dataclass

_NVDA_KEY = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Accessibility\ATs\nvda_nvda_v1"
_BACKUP_KEY = r"SOFTWARE\TechVisionGh\KasaScreenReader\NvdaRestartRepair"
_POLICY = "PassiveAutoStartBehavior"
_ORIGINAL = "OriginalPolicy"  # DWORD 0 = original zero, 2 = originally absent


@dataclass(frozen=True)
class RestartStatus:
    policy: str  # legacy, modern, not_registered, unknown
    backup: bool = False

    @property
    def can_repair(self) -> bool:
        return self.policy == "legacy"

    @property
    def can_restore(self) -> bool:
        return self.policy == "modern" and self.backup

    @property
    def message(self) -> str:
        return {
            "legacy": "Windows is configured to use NVDA's legacy auto-start behavior, which can start it after permission prompts.",
            "modern": "NVDA already uses Windows' sign-in-only automatic start behavior.",
            "not_registered": "Windows has no installed NVDA accessibility registration to repair.",
            "unknown": "Kasa could not safely determine NVDA's Windows automatic start behavior.",
        }[self.policy]


def restart_status() -> RestartStatus:  # pragma: no cover - registry access tested on Windows
    """Read the 64-bit Windows keys; do not change anything at startup or on diagnosis."""
    import winreg as reg
    access = reg.KEY_READ | reg.KEY_WOW64_64KEY
    try:
        key = reg.OpenKey(reg.HKEY_LOCAL_MACHINE, _NVDA_KEY, 0, access)
    except FileNotFoundError:
        return RestartStatus("not_registered")
    except OSError:
        return RestartStatus("unknown")
    try:
        with key:
            exe, kind = reg.QueryValueEx(key, "ATExe")
            if kind != reg.REG_SZ or not isinstance(exe, str) or exe.casefold() != "nvda.exe":
                return RestartStatus("unknown")
            try:
                value, kind = reg.QueryValueEx(key, _POLICY)
                original_state = value
            except FileNotFoundError:
                value, kind, original_state = 0, reg.REG_DWORD, 2
            if kind != reg.REG_DWORD or value not in (0, 1):
                return RestartStatus("unknown")
    except OSError:
        return RestartStatus("unknown")
    try:
        with reg.OpenKey(reg.HKEY_LOCAL_MACHINE, _BACKUP_KEY, 0, access) as key:
            original, kind = reg.QueryValueEx(key, _ORIGINAL)
            if kind != reg.REG_DWORD or original not in (0, 2):
                return RestartStatus("unknown")
            if value == 0 and original_state != original:
                return RestartStatus("unknown")  # do not offer repair against a conflicting backup
            backup = True
    except FileNotFoundError:
        backup = False
    except OSError:
        return RestartStatus("unknown")
    return RestartStatus("modern" if value == 1 else "legacy", backup)


@dataclass(frozen=True)
class AutoStartPreferences:
    after_sign_in: bool | None
    sign_in_screen: bool | None

    @property
    def message(self) -> str:
        words = {True: "on", False: "off", None: "unknown"}
        return (f"NVDA automatic start after sign-in for this Windows account: {words[self.after_sign_in]}. "
                f"NVDA use during Windows sign-in: {words[self.sign_in_screen]}.")


def autostart_preferences() -> AutoStartPreferences:
    """Diagnose the two NVDA General preferences without reading unrelated reader names aloud or changing them."""
    import winreg as reg
    path = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Accessibility"
    access = reg.KEY_READ | reg.KEY_WOW64_64KEY

    def configured(hive) -> bool | None:
        try:
            with reg.OpenKey(hive, path, 0, access) as key:
                value, kind = reg.QueryValueEx(key, "Configuration")
        except FileNotFoundError:
            return False
        except OSError:
            return None
        if kind != reg.REG_SZ or not isinstance(value, str):
            return None
        return any(entry.strip().casefold() == "nvda_nvda_v1" for entry in value.split(","))

    return AutoStartPreferences(configured(reg.HKEY_CURRENT_USER), configured(reg.HKEY_LOCAL_MACHINE))


def repair_script(*, restore: bool = False) -> str:
    """Fixed, non-interactive elevated script. Back up the exact original value before writing.

    The caller asks for permission. Do not overwrite an unknown policy or a
    third-party change. The installer embeds this same repair at build time and
    calls it only after explicit consent; neither startup nor UAC hooks write it.
    """
    action = "$true" if restore else "$false"
    return rf"""$ErrorActionPreference = 'Stop'
$restore = {action}
$root = [Microsoft.Win32.RegistryKey]::OpenBaseKey([Microsoft.Win32.RegistryHive]::LocalMachine, [Microsoft.Win32.RegistryView]::Registry64)
$at = $null
$backup = $null
try {{
    $at = $root.OpenSubKey('{_NVDA_KEY}', $true)
    if ($null -eq $at -or $at.GetValue('ATExe') -ne 'nvda.exe' -or
        $at.GetValueKind('ATExe') -ne [Microsoft.Win32.RegistryValueKind]::String) {{
        throw 'NVDA registration is missing or unrecognized'
    }}
    $name = '{_POLICY}'
    $present = $at.GetValueNames() -contains $name
    $current = 2
    if ($present) {{
        if ($at.GetValueKind($name) -ne [Microsoft.Win32.RegistryValueKind]::DWord) {{ throw 'Unexpected policy type' }}
        $current = $at.GetValue($name)
        if ($current -notin @(0, 1)) {{ throw 'Unexpected policy value' }}
    }}
    $backup = $root.OpenSubKey('{_BACKUP_KEY}', $true)
    $original = $null
    if ($null -ne $backup -and $backup.GetValueNames() -contains '{_ORIGINAL}') {{
        $original = $backup.GetValue('{_ORIGINAL}')
        if ($backup.GetValueKind('{_ORIGINAL}') -ne [Microsoft.Win32.RegistryValueKind]::DWord -or
            $original -notin @(0, 2)) {{ throw 'Unknown backup format' }}
    }}
    if ($restore) {{
        if ($null -eq $original -or $current -ne 1) {{ throw 'No unchanged Kasa repair to restore' }}
        if ($original -eq 2) {{ $at.DeleteValue($name, $false) }}
        else {{ $at.SetValue($name, 0, [Microsoft.Win32.RegistryValueKind]::DWord) }}
        $at.Flush()
        $backup.DeleteValue('{_ORIGINAL}', $true)
        $backup.Flush()
    }} else {{
        if ($current -eq 1) {{ return }}
        if ($null -ne $original -and $original -ne $current) {{ throw 'Existing backup conflicts with current policy' }}
        if ($null -eq $backup) {{ $backup = $root.CreateSubKey('{_BACKUP_KEY}') }}
        if ($null -eq $original) {{
            $backup.SetValue('{_ORIGINAL}', $current, [Microsoft.Win32.RegistryValueKind]::DWord)
            $backup.Flush()
        }}
        $at.SetValue($name, 1, [Microsoft.Win32.RegistryValueKind]::DWord)
        $at.Flush()
    }}
}} finally {{
    if ($null -ne $backup) {{ $backup.Dispose() }}
    if ($null -ne $at) {{ $at.Dispose() }}
    $root.Dispose()
}}
"""
