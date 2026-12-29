"""Keep a verified long-message row while WhatsApp passively rebuilds its focus."""
from dataclasses import dataclass, replace

CONTAINERS = {"region", "landmark", "document", "list"}
LONG_MESSAGE = 700


@dataclass(frozen=True)
class Anchor:
    hwnd: int
    chat: int
    row: object
    keys: float
    wrapper_id: str = ""
    wrapper_role: str = ""


def scope(anchor, hwnd, chat):
    return bool(anchor and hwnd and (anchor.hwnd, anchor.chat) == (hwnd, chat))


def observe(anchor, node, hwnd, chat, keys, *, whatsapp, is_row, same_wrapper):
    if not node or not whatsapp or not hwnd or getattr(node, "is_protected", False):
        return None
    name = node.name or ""
    role = node.role.value
    rid = node.runtime_id
    if rid and name.strip() and is_row(node.class_name, role, name):
        return Anchor(hwnd, chat, node, keys)
    if (not scope(anchor, hwnd, chat) or role not in CONTAINERS or not rid
            or len(anchor.row.name or "") < LONG_MESSAGE):
        return None
    same_id = rid == anchor.wrapper_id and role == anchor.wrapper_role
    if name.strip():
        if not same_wrapper(anchor.row.name, name):
            return None
    elif not same_id and (anchor.wrapper_id or keys != anchor.keys):
        return None
    return replace(anchor, wrapper_id=rid, wrapper_role=role)


def recover(anchor, node, hwnd, chat, *, same_wrapper):
    """Snapshot lookup only: no provider calls or focus changes in the hook."""
    if not scope(anchor, hwnd, chat) or node is None or not anchor.wrapper_id:
        return None
    if (getattr(node, "is_protected", False) or node.runtime_id != anchor.wrapper_id
            or node.role.value != anchor.wrapper_role):
        return None
    name = node.name or ""
    if name.strip() and not same_wrapper(anchor.row.name, name):
        return None
    return anchor.row
