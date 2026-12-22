

def test_minus_one_position_is_not_read():
    """Windows Settings reports -1 for no position: "Search box, edit, -1 of -1" (22 December)."""
    from kasa_sr.core.models import AccessibleNode, Role
    node = AccessibleNode(runtime_id="a", name="Find a setting", role=Role.EDIT, position_in_set=-1, set_size=-1)
    assert "-1" not in node.to_summary(focus=True)
    node = AccessibleNode(runtime_id="b", name="Speakers", role=Role.LIST_ITEM, position_in_set=2, set_size=3)
    assert "2 of 3" in node.to_summary(focus=True)
    node = AccessibleNode(runtime_id="c", name="Odd", role=Role.LIST_ITEM, position_in_set=0, set_size=0)
    assert " of " not in node.to_summary(focus=True)


def test_focus_state_classes_do_not_make_a_new_focus():
    """Alt+Tab into ChatGPT: "ProseMirror" then "ProseMirror ProseMirror-focused" was read twice (22 December)."""
    from kasa_sr.core.focus_context import stable_class
    assert stable_class("ProseMirror ProseMirror-focused") == stable_class("ProseMirror")
    assert stable_class("cds-btn hover:text-primary focus-visible:ring active:scale-95") == "cds-btn"
    assert stable_class("x1hx0egp interactive") == "x1hx0egp interactive"
    assert stable_class("WindowsForms10.BUTTON.app.0") == "WindowsForms10.BUTTON.app.0"
