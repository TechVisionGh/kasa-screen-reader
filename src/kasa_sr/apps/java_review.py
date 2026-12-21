"""Convert a bounded Java Access Bridge snapshot into read-only control review."""
from ..core.models import Role
from .studio_review import ReviewItem, clean, credential_label

# UIA-shaped role numbers only for common review presentation/categories.
# They are not UIA identities, native patterns or grid coordinates.
_REVIEW_ROLES = {
    Role.BUTTON: 50000, Role.CHECKBOX: 50002, Role.COMBOBOX: 50003,
    Role.EDIT: 50004, Role.LINK: 50005, Role.LIST_ITEM: 50007,
    Role.MENU_ITEM: 50011, Role.PROGRESS: 50012, Role.RADIO: 50013,
    Role.SLIDER: 50015, Role.TAB: 50019, Role.TEXT: 50020,
    Role.TREE_ITEM: 50024, Role.TABLE: 50036, Role.CELL: 50029,
    Role.ROW: 50029, Role.HEADER: 50035, Role.ROW_HEADER: 50034,
    Role.STATUS: 50020, Role.ALERT: 50020, Role.HEADING: 50020,
}


def java_items(records, program):
    entries = []
    for path, context, raw in records:
        # Defense in depth: never present protected/hidden Java objects.
        if not raw.get("visible") or raw.get("is_password"):
            continue
        if any(credential_label(v) for v in (*context, raw.get("name") or "", raw.get("description") or "")):
            continue
        role = Role(raw["role"])
        kind = _REVIEW_ROLES.get(role, 50025)
        value = raw.get("value")
        description = clean(raw.get("description"))
        check = 1 if raw.get("checked") else None
        if role in (Role.CHECKBOX, Role.RADIO) and not raw.get("check_unknown"):
            check = int(bool(raw.get("checked")))
        expand = 1 if raw.get("expanded") else 0 if raw.get("collapsed") else None
        # No inferred table coordinates or required/valid states. A negative
        # identity namespace prevents accidental matching with UIA runtime IDs.
        entries.append(ReviewItem((-1, *path), kind, clean(raw.get("name")),
                                  tuple(clean(v) for v in context), clean(value),
                                  toggle=check, selected=True if raw.get("selected") else None,
                                  enabled=not raw.get("disabled"), focusable=False,
                                  focused=bool(raw.get("focused")), program=program,
                                  read_only=True if raw.get("readonly") else None,
                                  item_status=description, expand_state=expand,
                                  explicit_blank=role == Role.EDIT and value == ""))
    return entries
