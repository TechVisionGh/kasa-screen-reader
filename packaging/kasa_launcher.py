"""PyInstaller entry script. Imports the package absolutely (running __main__.py directly breaks
its relative imports) and gives windowed builds somewhere to write when there is no console.

Before anything heavy is loaded it does the two things you notice when you press Ctrl+Alt+K:
* If Kasa is already running, it only tells that copy to restart its speech, and closes at once (it used to load
  all of Kasa first, just to say "already running").
* Otherwise it plays Kasa's start chime straight away, so you know the key was heard while the rest loads.
"""

import os
import sys


def _ensure_streams() -> None:
    if sys.stdout is None or sys.stderr is None:  # --windowed build has no console
        base = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "KasaScreenReader")
        os.makedirs(base, exist_ok=True)
        stream = open(os.path.join(base, "console.log"), "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stdout or stream
        sys.stderr = sys.stderr or stream


def _quick_start() -> bool:
    """True when this copy should go on loading Kasa; False when it handed over to a running copy."""
    if sys.platform != "win32" or len(sys.argv) > 1:  # Safe Mode and command line options: the full checks
        return True
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = wintypes.HANDLE
    k32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    handle = k32.CreateMutexW(None, False, "Local\\KasaScreenReaderScreenReader")
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS: Kasa is running
        k32.OpenEventW.restype = wintypes.HANDLE
        k32.OpenEventW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
        k32.SetEvent.argtypes = [wintypes.HANDLE]
        event = k32.OpenEventW(0x0002, False, "Local\\KasaScreenReaderRestartSpeech")  # EVENT_MODIFY_STATE
        if event:
            k32.SetEvent(event)
            return False
        return True  # an older Kasa without the restart signal: let it say "already running"
    _quick_start.handle = handle  # held for the life of this Kasa
    os.environ["KASA_INSTANCE_HELD"] = "1"
    try:
        import winsound
        base = os.path.join(os.environ.get("APPDATA", ""), "KasaScreenReader")
        chime = os.path.join(base, "sounds", "start.wav")
        wanted = True
        try:
            import json
            with open(os.path.join(base, "settings.json"), encoding="utf-8") as f:
                wanted = json.load(f).get("startup_sound", True) is not False
        except Exception:
            pass
        if wanted and os.path.exists(chime):
            winsound.PlaySound(chime, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
            os.environ["KASA_CHIME_PLAYED"] = "1"
    except Exception:
        pass
    return True


_ensure_streams()

if __name__ == "__main__":
    if sys.argv[1:] == ["--uia-helper"]:
        # Kasa's UI Automation helper process (kasa_sr/platform_win/uia_helper.py): slow searches run here, so a
        # program that stops answering can never freeze Kasa itself.
        from kasa_sr.platform_win.uia_helper import main as helper_main
        raise SystemExit(helper_main())
    if sys.argv[1:] == ["--process-supervisor-self-test"]:
        from kasa_sr.platform_win.process_supervisor import self_test
        raise SystemExit(self_test())
    if len(sys.argv) == 5 and sys.argv[1] == "--process-supervisor":
        from kasa_sr.platform_win.process_supervisor import monitor
        raise SystemExit(monitor(int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]))
    if not _quick_start():
        raise SystemExit(0)
    if sys.argv[1:] == ["--protection-self-test"]:
        from kasa_sr.speech import assistant_actions, assistant_commands, text_cleanup
        from importlib.machinery import EXTENSION_SUFFIXES
        modules = (assistant_actions, assistant_commands, text_cleanup)
        if not all(any(module.__file__.endswith(suffix) for suffix in EXTENSION_SUFFIXES) for module in modules):
            raise SystemExit("Native protection module missing.")
        if (assistant_commands.interpret_request("open notepad") != "notepad"
                or assistant_actions.typed_text("type how are you doing") != "how are you doing"
                or text_cleanup.clean_for_speech("hello") != "hello"):
            raise SystemExit("Protected native module functional check failed.")
        raise SystemExit(0)
    from kasa_sr.__main__ import main  # noqa: E402
    raise SystemExit(main())
