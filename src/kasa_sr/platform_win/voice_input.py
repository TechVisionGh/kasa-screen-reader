"""Read input activity and insert Unicode directly into an approved Windows editor."""

import ctypes
from ctypes import wintypes


def input_tick() -> int:
    class LastInput(ctypes.Structure):
        _fields_ = [("size", wintypes.UINT), ("time", wintypes.DWORD)]

    value = LastInput(ctypes.sizeof(LastInput), 0)
    if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(value)):
        raise OSError("Windows did not report the last input time.")
    return int(value.time)


def type_text(text: str) -> bool:
    class Keyboard(ctypes.Structure):
        _fields_ = [("vk", wintypes.WORD), ("scan", wintypes.WORD), ("flags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]

    class Mouse(ctypes.Structure):
        _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG), ("data", wintypes.DWORD),
                    ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]

    class Payload(ctypes.Union):
        _fields_ = [("key", Keyboard), ("mouse", Mouse)]

    class Input(ctypes.Structure):
        _fields_ = [("kind", wintypes.DWORD), ("payload", Payload)]

    raw = text.encode("utf-16-le")
    keys = [int.from_bytes(raw[i:i + 2], "little") for i in range(0, len(raw), 2)]
    inputs = (Input * (len(keys) * 2))()
    for i, key in enumerate(keys):
        inputs[i * 2] = Input(1, Payload(key=Keyboard(0, key, 4, 0, 0)))
        inputs[i * 2 + 1] = Input(1, Payload(key=Keyboard(0, key, 6, 0, 0)))
    send = ctypes.windll.user32.SendInput
    return bool(keys) and send(len(inputs), inputs, ctypes.sizeof(Input)) == len(inputs)
