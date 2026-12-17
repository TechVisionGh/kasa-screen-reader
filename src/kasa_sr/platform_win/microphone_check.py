"""Short, user-requested Windows microphone recording and immediate local playback."""
from __future__ import annotations

from pathlib import Path
import tempfile
import uuid
import wave


def record_and_play(wait, seconds: float = 4.0) -> bool:
    import ctypes
    from ctypes import wintypes
    import winsound

    winmm = ctypes.WinDLL("winmm")
    send = winmm.mciSendStringW
    send.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.UINT, wintypes.HWND]
    send.restype = wintypes.DWORD
    alias = "kasa" + uuid.uuid4().hex

    def command(words: str) -> None:
        number = send(words, None, 0, None)
        if number:
            raise OSError(f"Windows audio capture error {number}")

    with tempfile.TemporaryDirectory(prefix="kasa-mic-") as temporary:
        path = Path(temporary) / "test.wav"
        command(f"open new type waveaudio alias {alias}")
        try:
            command(f"record {alias}")
            if wait(seconds):
                return False
            command(f"stop {alias}")
            command(f'save {alias} "{path}"')
        finally:
            send(f"close {alias}", None, 0, None)
        try:
            with wave.open(str(path), "rb") as sound:
                if sound.getnframes() == 0:
                    raise OSError("Windows returned an empty microphone recording.")
        except wave.Error as exc:
            raise OSError("Windows returned an unreadable microphone recording.") from exc
        winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_NODEFAULT)
        return True


_CONSENT = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\microphone"

PRIVACY_ALL = ("Windows privacy settings have the microphone turned off for this computer. Open Settings, "
               "Privacy and security, Microphone, and turn on Microphone access.")
PRIVACY_APPS = ("Windows privacy settings do not let apps use the microphone. Open Settings, Privacy and "
                "security, Microphone, and turn on Let apps access your microphone.")
PRIVACY_DESKTOP = ("Windows privacy settings do not let desktop apps like Kasa use the microphone. Open Settings, "
                   "Privacy and security, Microphone, and turn on Let desktop apps access your microphone.")
NO_DEVICE = ("Windows has no working recording device. Plug in a microphone or headset, or enable it in Sound "
             "settings, Input.")


def privacy_problem(read=None) -> str:
    """Words to say when Windows privacy blocks the microphone, or "" when it does not. ``read(root, key)`` is
    for tests; it returns the "Value" string stored under the key."""
    if read is None:
        import winreg

        def read(root: str, key: str) -> str:
            hive = winreg.HKEY_LOCAL_MACHINE if root == "HKLM" else winreg.HKEY_CURRENT_USER
            try:
                with winreg.OpenKey(hive, key) as k:
                    return str(winreg.QueryValueEx(k, "Value")[0])
            except OSError:
                return ""
    if read("HKLM", _CONSENT).casefold() == "deny":
        return PRIVACY_ALL
    if read("HKCU", _CONSENT).casefold() == "deny":
        return PRIVACY_APPS
    if (read("HKCU", _CONSENT + r"\NonPackaged").casefold() == "deny"
            or read("HKLM", _CONSENT + r"\NonPackaged").casefold() == "deny"):
        return PRIVACY_DESKTOP
    return ""


def recording_device() -> tuple:  # pragma: no cover - Windows only
    """(number of recording devices, name of the default one or "")."""
    import ctypes
    from ctypes import wintypes

    class Caps(ctypes.Structure):
        _fields_ = [("wMid", wintypes.WORD), ("wPid", wintypes.WORD), ("vDriverVersion", wintypes.UINT),
                    ("szPname", wintypes.WCHAR * 32), ("dwFormats", wintypes.DWORD), ("wChannels", wintypes.WORD),
                    ("wReserved1", wintypes.WORD)]
    winmm = ctypes.WinDLL("winmm")
    count = int(winmm.waveInGetNumDevs())
    if count == 0:
        return 0, ""
    device, flags = wintypes.DWORD(0), wintypes.DWORD(0)
    try:  # DRVM_MAPPER_PREFERRED_GET: ask Windows, rather than assuming device 0 is the default
        winmm.waveInMessage.argtypes = [wintypes.HANDLE, wintypes.UINT, ctypes.c_size_t, ctypes.c_size_t]
        winmm.waveInMessage.restype = wintypes.DWORD
        result = winmm.waveInMessage(wintypes.HANDLE(0xFFFFFFFF), 0x2015,
                                    ctypes.addressof(device), ctypes.addressof(flags))
        if result:
            return count, ""
    except Exception:
        return count, ""
    caps = Caps()
    winmm.waveInGetDevCapsW.argtypes = [ctypes.c_size_t, ctypes.POINTER(Caps), wintypes.UINT]
    winmm.waveInGetDevCapsW.restype = wintypes.UINT
    if winmm.waveInGetDevCapsW(device.value, ctypes.byref(caps), ctypes.sizeof(caps)):
        return count, ""
    return count, caps.szPname.strip()


def diagnose(read=None, device=None) -> str:
    """Why the microphone gives Kasa no sound, in words a user can act on."""
    try:
        problem = privacy_problem(read)
    except Exception:
        problem = ""
    if problem:
        return problem
    try:
        count, name = (device or recording_device)()
    except Exception:
        count, name = -1, ""
    if count < 0:
        return ""  # could not ask Windows: claim nothing
    if count == 0:
        return NO_DEVICE
    which = f"Your recording device, {name}," if name else "Your recording device"
    return (f"{which} sends no sound to Kasa. It may be muted, unplugged, or not the one you speak into. Open "
            "Sound settings, Input, choose the microphone you use and check that its volume is up.")
