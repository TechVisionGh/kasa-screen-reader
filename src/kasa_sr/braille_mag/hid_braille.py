"""Braille displays that follow the USB HID braille standard (usage page 0x41), over USB or Bluetooth.

Most displays made since 2018 speak it: Freedom Scientific Focus (5th generation), HumanWare Brailliant BI X and
Mantis Q40, APH Chameleon and Mantis, Orbit Reader 20 and 40, NLS eReader and others, without any driver from
the maker. NVDA's "Standard HID braille display" driver uses the same protocol.

Kasa opens the display twice: one handle writes the cells, the other waits for key presses on its own thread.
"""
from __future__ import annotations

import ctypes
import threading
from ctypes import POINTER, byref, sizeof
from ctypes import wintypes
from typing import Callable, Dict, List, Optional, Tuple

BRAILLE_PAGE = 0x41
EIGHT_DOT_CELL, SIX_DOT_CELL = 0x02, 0x03
ROUTER_SETS = (0xFA, 0xFB, 0xFC)
ROUTER_KEY = 0x100
#: Button usages on the braille page and the names Kasa gives them.
KEY_NAMES = {**{0x201 + i: f"dot{i + 1}" for i in range(8)}, 0x209: "space", 0x20A: "leftSpace", 0x20B: "rightSpace",
             0x210: "joystickCenter", 0x211: "joystickUp", 0x212: "joystickDown", 0x213: "joystickLeft",
             0x214: "joystickRight", 0x215: "dpadCenter", 0x216: "dpadUp", 0x217: "dpadDown", 0x218: "dpadLeft",
             0x219: "dpadRight", 0x21A: "panLeft", 0x21B: "panRight", 0x21C: "rockerUp", 0x21D: "rockerDown",
             0x21E: "rockerPress"}

HidP_Input, HidP_Output = 0, 1


class HIDP_CAPS(ctypes.Structure):
    _fields_ = [("Usage", wintypes.USHORT), ("UsagePage", wintypes.USHORT),
                ("InputReportByteLength", wintypes.USHORT), ("OutputReportByteLength", wintypes.USHORT),
                ("FeatureReportByteLength", wintypes.USHORT), ("Reserved", wintypes.USHORT * 17),
                ("NumberLinkCollectionNodes", wintypes.USHORT), ("NumberInputButtonCaps", wintypes.USHORT),
                ("NumberInputValueCaps", wintypes.USHORT), ("NumberInputDataIndices", wintypes.USHORT),
                ("NumberOutputButtonCaps", wintypes.USHORT), ("NumberOutputValueCaps", wintypes.USHORT),
                ("NumberOutputDataIndices", wintypes.USHORT), ("NumberFeatureButtonCaps", wintypes.USHORT),
                ("NumberFeatureValueCaps", wintypes.USHORT), ("NumberFeatureDataIndices", wintypes.USHORT)]


class _Range(ctypes.Structure):
    _fields_ = [("UsageMin", wintypes.USHORT), ("UsageMax", wintypes.USHORT), ("StringMin", wintypes.USHORT),
                ("StringMax", wintypes.USHORT), ("DesignatorMin", wintypes.USHORT),
                ("DesignatorMax", wintypes.USHORT), ("DataIndexMin", wintypes.USHORT),
                ("DataIndexMax", wintypes.USHORT)]


class _NotRange(ctypes.Structure):
    _fields_ = [("Usage", wintypes.USHORT), ("Reserved1", wintypes.USHORT), ("StringIndex", wintypes.USHORT),
                ("Reserved2", wintypes.USHORT), ("DesignatorIndex", wintypes.USHORT),
                ("Reserved3", wintypes.USHORT), ("DataIndex", wintypes.USHORT), ("Reserved4", wintypes.USHORT)]


class _U(ctypes.Union):
    _fields_ = [("Range", _Range), ("NotRange", _NotRange)]


class HIDP_VALUE_CAPS(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("UsagePage", wintypes.USHORT), ("ReportID", ctypes.c_ubyte), ("IsAlias", wintypes.BOOLEAN),
                ("BitField", wintypes.USHORT), ("LinkCollection", wintypes.USHORT), ("LinkUsage", wintypes.USHORT),
                ("LinkUsagePage", wintypes.USHORT), ("IsRange", wintypes.BOOLEAN),
                ("IsStringRange", wintypes.BOOLEAN), ("IsDesignatorRange", wintypes.BOOLEAN),
                ("IsAbsolute", wintypes.BOOLEAN), ("HasNull", wintypes.BOOLEAN), ("Reserved", ctypes.c_ubyte),
                ("BitSize", wintypes.USHORT), ("ReportCount", wintypes.USHORT), ("Reserved2", wintypes.USHORT * 5),
                ("UnitsExp", wintypes.ULONG), ("Units", wintypes.ULONG), ("LogicalMin", wintypes.LONG),
                ("LogicalMax", wintypes.LONG), ("PhysicalMin", wintypes.LONG), ("PhysicalMax", wintypes.LONG),
                ("u", _U)]


class HIDP_BUTTON_CAPS(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("UsagePage", wintypes.USHORT), ("ReportID", ctypes.c_ubyte), ("IsAlias", wintypes.BOOLEAN),
                ("BitField", wintypes.USHORT), ("LinkCollection", wintypes.USHORT), ("LinkUsage", wintypes.USHORT),
                ("LinkUsagePage", wintypes.USHORT), ("IsRange", wintypes.BOOLEAN),
                ("IsStringRange", wintypes.BOOLEAN), ("IsDesignatorRange", wintypes.BOOLEAN),
                ("IsAbsolute", wintypes.BOOLEAN), ("ReportCount", wintypes.USHORT), ("Reserved2", wintypes.USHORT),
                ("Reserved", wintypes.ULONG * 9), ("u", _U)]


class HIDP_DATA(ctypes.Structure):
    _fields_ = [("DataIndex", wintypes.USHORT), ("Reserved", wintypes.USHORT), ("RawValue", wintypes.ULONG)]


def button_map(caps: List[Tuple[int, int, bool, int, int, int, int]]) -> Dict[int, Tuple[str, int]]:
    """Data index -> ("router", n) or (key name, 0), from button capabilities given as
    (usage page, link usage, is range, usage min, usage max, data index min, data index max)."""
    out: Dict[int, Tuple[str, int]] = {}
    for page, link, is_range, umin, umax, dmin, dmax in caps:
        if page != BRAILLE_PAGE:
            continue
        for k, idx in enumerate(range(dmin, dmax + 1)):
            usage = umin + k if is_range and umax > umin else umin
            if link in ROUTER_SETS or usage == ROUTER_KEY:
                out[idx] = ("router", k)
            elif usage in KEY_NAMES:
                out[idx] = (KEY_NAMES[usage], 0)
    return out


def dots_of(keys: List[str]) -> int:
    """The dot pattern of braille keys pressed together."""
    return sum(1 << (int(k[3:]) - 1) for k in keys if k.startswith("dot") and k[3:].isdigit())


class HidBrailleDisplay:  # pragma: no cover - Windows and a display needed
    """One connected display: ``cells`` wide; ``write`` shows cells; ``on_keys`` gets each chord released."""

    def __init__(self, path: str, on_keys: Callable[[List[str], List[int]], None]) -> None:
        self.path = path
        self.on_keys = on_keys
        self._hid = ctypes.WinDLL("hid")
        self._k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._k32.CreateFileW.restype = wintypes.HANDLE
        self._k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                          wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
        self._k32.ReadFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p]
        self._k32.WriteFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p]
        self._k32.CloseHandle.argtypes = [wintypes.HANDLE]
        self._k32.CancelIoEx.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
        self._hid.HidD_GetPreparsedData.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
        for name in ("HidP_GetCaps", "HidD_FreePreparsedData"):
            getattr(self._hid, name).argtypes = [ctypes.c_void_p] + ([ctypes.c_void_p] if name == "HidP_GetCaps" else [])
        self._hid.HidP_GetValueCaps.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
        self._hid.HidP_GetButtonCaps.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
        self._hid.HidP_MaxDataListLength.argtypes = [ctypes.c_int, ctypes.c_void_p]
        self._hid.HidP_GetData.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                           ctypes.c_void_p, wintypes.ULONG]
        self._hid.HidP_GetData.restype = ctypes.c_long
        self._hid.HidP_SetUsageValueArray.argtypes = [ctypes.c_int, wintypes.USHORT, wintypes.USHORT, wintypes.USHORT,
                                                      ctypes.c_void_p, wintypes.USHORT, ctypes.c_void_p,
                                                      ctypes.c_void_p, wintypes.ULONG]
        self._write_handle = self._read_handle = None
        self._pp = ctypes.c_void_p()
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._close_lock = threading.Lock()
        self._closed = False
        self._thread = None
        try:
            self._write_handle = self._open()
            self._read_handle = self._open()
            if not self._hid.HidD_GetPreparsedData(self._write_handle, byref(self._pp)):
                raise OSError("no HID description")
            self.caps = HIDP_CAPS()
            if self._hid.HidP_GetCaps(self._pp, byref(self.caps)) != 0x00110000:
                raise OSError("invalid HID description")
            if self.caps.UsagePage != BRAILLE_PAGE:
                raise OSError("not a braille display")
            self._cell_cap = self._find_cells()
            if self._cell_cap is None:
                raise OSError("no braille cells")
            self.cells = int(self._cell_cap.ReportCount)
            if not 1 <= self.cells <= 512 or not self.caps.OutputReportByteLength:
                raise OSError("invalid braille output report")
            self.six_dot = self._cell_usage == SIX_DOT_CELL
            self._buttons = self._find_buttons()
            self._thread = threading.Thread(target=self._read_loop, name="kasa-braille-keys", daemon=True)
            self._thread.start()
        except Exception:
            self.close(blank=False)
            raise

    def _open(self):
        h = self._k32.CreateFileW(self.path, 0xC0000000, 3, None, 3, 0, None)  # read+write, shared, existing
        if not h or h == wintypes.HANDLE(-1).value:
            raise OSError(f"cannot open {self.path}")
        return h

    def _find_cells(self) -> Optional[HIDP_VALUE_CAPS]:
        n = wintypes.USHORT(self.caps.NumberOutputValueCaps)
        arr = (HIDP_VALUE_CAPS * max(1, n.value))()
        self._hid.HidP_GetValueCaps(HidP_Output, arr, byref(n), self._pp)
        for cap in arr[:n.value]:
            usage = cap.Range.UsageMin if cap.IsRange else cap.NotRange.Usage
            if cap.UsagePage == BRAILLE_PAGE and usage in (EIGHT_DOT_CELL, SIX_DOT_CELL):
                self._cell_usage = usage
                return cap
        return None

    def _find_buttons(self) -> Dict[int, Tuple[str, int]]:
        n = wintypes.USHORT(self.caps.NumberInputButtonCaps)
        arr = (HIDP_BUTTON_CAPS * max(1, n.value))()
        self._hid.HidP_GetButtonCaps(HidP_Input, arr, byref(n), self._pp)
        caps = []
        for cap in arr[:n.value]:
            if cap.IsRange:
                caps.append((cap.UsagePage, cap.LinkUsage, True, cap.Range.UsageMin, cap.Range.UsageMax,
                             cap.Range.DataIndexMin, cap.Range.DataIndexMax))
            else:
                caps.append((cap.UsagePage, cap.LinkUsage, False, cap.NotRange.Usage, cap.NotRange.Usage,
                             cap.NotRange.DataIndex, cap.NotRange.DataIndex))
        return button_map(caps)

    def write(self, cells: List[int]) -> None:
        cells = (list(cells) + [0] * self.cells)[:self.cells]
        if self.six_dot:
            cells = [c & 0x3F for c in cells]
        size = self.caps.OutputReportByteLength
        report = (ctypes.c_char * size)()
        report[0] = bytes([self._cell_cap.ReportID])
        data = (ctypes.c_char * len(cells)).from_buffer_copy(bytes(cells))
        with self._lock:
            if self._stop.is_set():
                raise OSError("braille display closed")
            self._write_report(data, len(cells), report, size)

    def _write_report(self, data, cells, report, size) -> None:
        status = self._hid.HidP_SetUsageValueArray(HidP_Output, BRAILLE_PAGE, self._cell_cap.LinkCollection,
                                                 self._cell_usage, data, cells, self._pp, report, size)
        if status != 0x00110000:
            raise OSError("braille report could not be encoded")
        written = wintypes.DWORD()
        if not self._k32.WriteFile(self._write_handle, report, size, byref(written), None) or written.value != size:
            raise OSError("braille display did not accept the complete report")

    def _read_loop(self) -> None:
        size = self.caps.InputReportByteLength
        max_data = self._hid.HidP_MaxDataListLength(HidP_Input, self._pp)
        held: List[str] = []
        routers: List[int] = []
        while not self._stop.is_set():
            buf = (ctypes.c_char * size)()
            got = wintypes.DWORD()
            if not self._k32.ReadFile(self._read_handle, buf, size, byref(got), None) or got.value != size:
                # A disconnect or truncated report must not release a chord in another session.
                held, routers = [], []
                if self._stop.wait(0.5):
                    return
                continue
            if self._stop.is_set():
                return
            items = (HIDP_DATA * max(1, max_data))()
            count = wintypes.ULONG(max_data)
            if self._hid.HidP_GetData(HidP_Input, items, byref(count), self._pp, buf, size) != 0x00110000:
                held, routers = [], []
                continue  # HIDP_STATUS_SUCCESS
            down_keys, down_routers = [], []
            for item in items[:count.value]:
                name, n = self._buttons.get(item.DataIndex, ("", 0))
                if name == "router":
                    down_routers.append(n)
                elif name:
                    down_keys.append(name)
            if down_keys or down_routers:
                held = sorted(set(held) | set(down_keys))
                routers = sorted(set(routers) | set(down_routers))
            elif held or routers:
                chord, chord_routers, held, routers = held, routers, [], []
                try:
                    if not self._stop.is_set():
                        self.on_keys(chord, chord_routers)  # on release: a chord is all keys held
                except Exception:
                    pass

    def close(self, blank: bool = True) -> None:
        with self._close_lock:
            if self._closed:
                return
            self._closed = True
            # Blank only when requested and there is no outstanding write. Reconnect must
            # never blank the new session on the same physical device.
            if blank and getattr(self, "cells", 0) and self._lock.acquire(blocking=False):
                try:
                    size = self.caps.OutputReportByteLength
                    report = (ctypes.c_char * size)()
                    report[0] = bytes([self._cell_cap.ReportID])
                    data = (ctypes.c_char * self.cells)()
                    self._write_report(data, self.cells, report, size)
                except Exception:
                    pass
                finally:
                    self._lock.release()
            self._stop.set()
            for h in (self._read_handle, self._write_handle):
                if h:
                    try:
                        self._k32.CancelIoEx(h, None)
                    except Exception:
                        pass
                    try:
                        self._k32.CloseHandle(h)
                    except Exception:
                        pass
            # The native HID description is shared by the read and write paths.
            # Do not free it while either may still be using it.
            def release():
                thread = self._thread
                if thread is not None and thread.ident is not None:
                    thread.join()
                with self._lock:
                    if self._pp.value:
                        self._hid.HidD_FreePreparsedData(self._pp)
                        self._pp = ctypes.c_void_p()
            if self._pp.value:
                threading.Thread(target=release, name="kasa-braille-release", daemon=True).start()


class GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                ("Data4", ctypes.c_ubyte * 8)]


class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("InterfaceClassGuid", GUID), ("Flags", wintypes.DWORD),
                ("Reserved", ctypes.c_size_t)]


def hid_paths() -> List[str]:  # pragma: no cover - Windows only
    """Device paths of every HID device present."""
    hid, setup = ctypes.WinDLL("hid"), ctypes.WinDLL("setupapi")
    # 64-bit Windows: the device list handle does not fit a C int; say every argument's type (0.55.36 crashed
    # here on the owner's computer: "int too long to convert").
    setup.SetupDiGetClassDevsW.restype = wintypes.HANDLE
    setup.SetupDiGetClassDevsW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR, wintypes.HWND, wintypes.DWORD]
    setup.SetupDiEnumDeviceInterfaces.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD,
                                                  ctypes.c_void_p]
    setup.SetupDiGetDeviceInterfaceDetailW.argtypes = [wintypes.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                                                       wintypes.DWORD, ctypes.c_void_p, ctypes.c_void_p]
    setup.SetupDiDestroyDeviceInfoList.argtypes = [wintypes.HANDLE]
    guid = GUID()
    hid.HidD_GetHidGuid(byref(guid))
    devs = setup.SetupDiGetClassDevsW(byref(guid), None, None, 0x12)  # DIGCF_PRESENT | DIGCF_DEVICEINTERFACE
    paths: List[str] = []
    try:
        i = 0
        while True:
            data = SP_DEVICE_INTERFACE_DATA()
            data.cbSize = sizeof(data)
            if not setup.SetupDiEnumDeviceInterfaces(devs, None, byref(guid), i, byref(data)):
                break
            i += 1
            need = wintypes.DWORD()
            setup.SetupDiGetDeviceInterfaceDetailW(devs, byref(data), None, 0, byref(need), None)
            if not need.value:
                continue
            buf = ctypes.create_string_buffer(need.value)
            ctypes.cast(buf, POINTER(wintypes.DWORD))[0] = 8 if sizeof(ctypes.c_void_p) == 8 else 6
            if setup.SetupDiGetDeviceInterfaceDetailW(devs, byref(data), buf, need, None, None):
                paths.append(ctypes.wstring_at(ctypes.addressof(buf) + 4))
    finally:
        setup.SetupDiDestroyDeviceInfoList(devs)
    return paths


def is_braille_device(path: str) -> bool:  # pragma: no cover - Windows only
    """A look without opening the device for reading or writing: is it on the braille usage page?"""
    hid, k32 = ctypes.WinDLL("hid"), ctypes.WinDLL("kernel32")
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                wintypes.DWORD, wintypes.HANDLE]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    hid.HidD_GetPreparsedData.argtypes = [wintypes.HANDLE, ctypes.c_void_p]
    hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
    h = k32.CreateFileW(path, 0, 3, None, 3, 0, None)  # no access: enough to read its description
    if not h or h == wintypes.HANDLE(-1).value:
        return False
    try:
        pp = ctypes.c_void_p()
        if not hid.HidD_GetPreparsedData(h, byref(pp)):
            return False
        try:
            caps = HIDP_CAPS()
            hid.HidP_GetCaps(pp, byref(caps))
            return caps.UsagePage == BRAILLE_PAGE
        finally:
            hid.HidD_FreePreparsedData(pp)
    finally:
        k32.CloseHandle(h)


def find_display(on_keys) -> Optional[HidBrailleDisplay]:  # pragma: no cover - Windows only
    for path in hid_paths():
        try:
            if is_braille_device(path):
                return HidBrailleDisplay(path, on_keys)
        except Exception:
            continue
    return None
