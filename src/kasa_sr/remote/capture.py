"""While you control the other computer, your keys go there (NVDA Remote's control mode). Kasa key + F11 (Insert
or Caps Lock with F11) comes back to your own computer; that pair is never sent. A Kasa key on its own is held
back until the next key, so it can still be the start of Kasa key + F11."""
from __future__ import annotations

from typing import Callable, Optional, Tuple

KASA_KEYS = {0x2D, 0x14}  # Insert, Caps Lock
F11 = 0x7A

Key = Tuple[int, int, bool]  # vk, scan, extended


class KeyCapture:
    def __init__(self, send: Callable[[int, int, bool, bool], None], back_home: Callable[[], None]) -> None:
        self.send = send              # send(vk, scan, down, extended) to the other computer
        self.back_home = back_home
        self._held: Optional[Key] = None   # a Kasa key pressed and not yet sent
        self._sent_mod: Optional[int] = None
        self._eat_up: set = set()

    def feed(self, vk: int, scan: int, down: bool, ext: bool) -> bool:
        """Handle one key from the keyboard. Always True: the key does not reach this computer."""
        if not down and vk in self._eat_up:
            self._eat_up.discard(vk)
            return True
        if vk in KASA_KEYS:
            if down:
                if self._held is None and self._sent_mod is None:
                    self._held = (vk, scan, ext)
                return True
            if self._held is not None and self._held[0] == vk:
                held, self._held = self._held, None
                self.send(held[0], held[1], True, held[2])  # tapped alone: send the tap
                self.send(held[0], held[1], False, held[2])
                return True
            if self._sent_mod == vk:
                self._sent_mod = None
                self.send(vk, scan, False, ext)
            return True
        if down and vk == F11 and (self._held is not None or self._sent_mod is not None):
            if self._held is not None:
                self._eat_up.add(self._held[0])
            elif self._sent_mod is not None:
                self.send(self._sent_mod, 0, False, False)
                self._eat_up.add(self._sent_mod)
            self._held = self._sent_mod = None
            self._eat_up.add(F11)
            self.back_home()
            return True
        if down and self._held is not None:
            held, self._held = self._held, None
            self.send(held[0], held[1], True, held[2])
            self._sent_mod = held[0]
        self.send(vk, scan, down, ext)
        return True
