"""Session-only document markers. Never guess when an anchor is ambiguous."""
from dataclasses import dataclass


@dataclass(frozen=True)
class PlaceMarker:
    key: str
    kind: str
    text: str
    char: int

    @classmethod
    def capture(cls, item, char):
        if item.protected:
            return None
        return cls(item.key, item.kind, item.speech(), max(0, char))

    def resolve(self, buffer):
        def matches(item):
            return not item.protected and item.kind == self.kind and item.speech() == self.text
        if self.key:
            exact = [i for i, item in enumerate(buffer.items) if item.key == self.key and matches(item)]
            if len(exact) == 1:
                return exact[0], min(self.char, len(self.text))
        candidates = [i for i, item in enumerate(buffer.items) if matches(item)]
        if len(candidates) == 1:
            return candidates[0], min(self.char, len(self.text))
        return None
