

def test_minus_one_position_is_not_read():
    """Windows Settings reports -1 for no position: "Search box, edit, -1 of -1" (22 December)."""
    from kasa_sr.core.models import AccessibleNode, Role
    node = AccessibleNode(runtime_id="a", name="Find a setting", role=Role.EDIT, position_in_set=-1, set_size=-1)
    assert "-1" not in node.to_summary(focus=True)
    node = AccessibleNode(runtime_id="b", name="Speakers", role=Role.LIST_ITEM, position_in_set=2, set_size=3)
    assert "2 of 3" in node.to_summary(focus=True)
    node = AccessibleNode(runtime_id="c", name="Odd", role=Role.LIST_ITEM, position_in_set=0, set_size=0)
    assert " of " not in node.to_summary(focus=True)
