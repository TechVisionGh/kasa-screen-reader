"""Anchor virtual reading position across changing web accessibility trees."""
from collections import defaultdict


def same_document_root(left, right):
    # UIA builds keys as runtime identity + "|" + mutable page title.
    a, sep_a, _ = (left or "").partition("|")
    b, sep_b, _ = (right or "").partition("|")
    return bool(a and sep_a and sep_b and a == b)


def _signature(item):
    if item.protected:
        return None
    name = " ".join((item.name or "").split()).casefold()
    return (item.kind, name, item.level) if name else None


def restore_position(old, new, *, allow_index_fallback=True):
    """Prefer the exact reading item, then an unambiguous surviving neighbour.

    UIA IDs can be regenerated or reused, and one element can represent multiple
    wrapped lines. Never choose a duplicate solely because its runtime ID matches.
    No durable data or focus/scroll API calls; inspect only the two in-memory copies.
    """
    if not old.items or not new.items:
        return False
    index = min(old.index, len(old.items) - 1)
    keys, signatures = defaultdict(list), defaultdict(list)
    for i, item in enumerate(new.items):
        sig = _signature(item)
        if item.key:
            keys[item.key].append(i)
        if sig:
            signatures[sig].append(i)

    def match(item):
        sig = _signature(item)
        if item.key:
            hits = keys.get(item.key, ())
            if sig:
                hits = [i for i in hits if _signature(new.items[i]) == sig]
            elif item.protected:
                hits = [i for i in hits if new.items[i].protected and new.items[i].kind == item.kind]
            else:
                hits = [i for i in hits if new.items[i].kind == item.kind]
            if len(hits) == 1:
                return hits[0]
        hits = signatures.get(sig, ()) if sig else ()
        return hits[0] if len(hits) == 1 else None

    target = match(old.items[index])
    if target is not None:
        new.index = target
        return True
    # A neighbour ties the surviving context to the previous position after
    # insertion/removal. Keep the offset if possible, never cross the bounds.
    for distance in range(1, 13):
        for i in (index - distance, index + distance):
            if not 0 <= i < len(old.items):
                continue
            target = match(old.items[i])
            if target is not None:
                new.index = max(0, min(len(new.items) - 1, target + index - i))
                return True
    if allow_index_fallback:
        new.index = min(index, len(new.items) - 1)
    return False
