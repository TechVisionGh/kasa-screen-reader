"""Local accessibility profiles and guidance for controls Windows cannot describe."""

from __future__ import annotations

import json
from dataclasses import dataclass

from .models import AccessibleNode, Role, SemanticOrigin, State

EDITABLE = {Role.EDIT, Role.COMBOBOX, Role.DOCUMENT, Role.TERMINAL}


@dataclass(frozen=True)
class ProfileTarget:
    screen: str
    control: str

    @classmethod
    def from_node(cls, node: AccessibleNode) -> ProfileTarget | None:
        if (node.is_protected or node.role == Role.PASSWORD_EDIT or node.states & State.PASSWORD
                or not node.app_name or not node.window_title or not node.automation_id):
            return None
        screen = json.dumps([node.app_name.casefold(), node.window_title], ensure_ascii=False)
        control = json.dumps([node.framework_id, node.role.value, node.class_name, node.automation_id,
                              node.position_in_set, node.set_size], ensure_ascii=False)
        return cls(screen, control)


def apply_label(node: AccessibleNode, profiles: dict, legacy_labels: dict) -> bool:
    if node.is_protected or node.role == Role.PASSWORD_EDIT or node.states & State.PASSWORD:
        return False
    target = ProfileTarget.from_node(node)
    profile = profiles.get(target.screen, {}) if target else {}
    if profile.get("disabled"):
        return False
    label = profile.get("labels", {}).get(target.control) if target else None
    if not label and not node.name:
        label = legacy_labels.get(node.app_name, {}).get(node.label_key())
    if not label:
        return False
    node.name = label
    node.property_origins["name"] = SemanticOrigin.USER_PROFILE
    return True


def describe_access(node: AccessibleNode | None, private: bool = False) -> str:
    if private or (node and (node.is_protected or node.role == Role.PASSWORD_EDIT or node.states & State.PASSWORD)):
        return "Protected input. Kasa will leave its contents hidden."
    if node is None:
        return "Windows did not expose a focused control. Open the recovery menu and try local screen recognition."
    origin = node.get_property_origin("name").value
    if node.role == Role.UNKNOWN:
        return f"{origin} did not identify this control. Try nearby controls or local screen recognition."
    if not node.name and node.role != Role.TEXT:
        return f"{origin} exposed a {node.role.value} without a name. You can teach Kasa its label."
    if node.role in EDITABLE:
        return (f"Current control: {node.role.value}. Name source: {origin}. "
                "The application must expose its caret or text range for precise editing feedback.")
    return f"Current control: {node.role.value}. Name source: {origin}."


def export_profile(target: ProfileTarget, labels: dict[str, str]) -> str:
    return json.dumps({"format": "kasa-labels-1", "screen": target.screen, "labels": labels}, ensure_ascii=False)


def import_profile(raw: str, target: ProfileTarget) -> dict[str, str]:
    """Accept only declarative labels for the exact screen currently being reviewed."""
    if len(raw) > 100_000:
        raise ValueError("The profile is too large.")
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError) as exc:
        raise ValueError("The clipboard does not contain a Kasa label profile.") from exc
    if not isinstance(data, dict) or data.get("format") != "kasa-labels-1":
        raise ValueError("The clipboard does not contain a Kasa label profile.")
    if data.get("screen") != target.screen:
        raise ValueError("This profile belongs to a different screen.")
    labels = data.get("labels")
    if not isinstance(labels, dict) or not 1 <= len(labels) <= 200:
        raise ValueError("The profile must have between one and 200 labels.")
    clean = {}
    for control, label in labels.items():
        try:
            key = json.loads(control)
        except (ValueError, RecursionError) as exc:
            raise ValueError("The profile contains an invalid control identity.") from exc
        if (not isinstance(key, list) or len(key) != 6
                or any(not isinstance(part, str) for part in key[:4]) or not key[3]
                or any(part is not None and type(part) is not int for part in key[4:])
                or not isinstance(label, str) or len(control) > 1024 or not 1 <= len(label) <= 80
                or not label.isprintable() or not label.strip()):
            raise ValueError("The profile contains an invalid label or control identity.")
        clean[control] = label.strip()
    return clean
