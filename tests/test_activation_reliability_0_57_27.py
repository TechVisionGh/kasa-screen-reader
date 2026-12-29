"""Regression coverage for single-dispatch activation and verified menu selection."""
import ast
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1] / "src" / "kasa_sr" / "platform_win"


def method(file, name, namespace=None):
    tree = ast.parse((ROOT / file).read_text(encoding="utf-8"))
    node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)
    node.decorator_list = []
    scope = {"Any": object, **(namespace or {})}
    exec(compile(ast.Module(body=[node], type_ignores=[]), str(ROOT / file), "exec"), scope)
    return scope[name]


class ActivationTests(unittest.TestCase):
    def setUp(self):
        self.uia = types.ModuleType("comtypes.gen.UIAutomationClient")
        for name in ("Invoke", "Toggle", "SelectionItem", "LegacyIAccessible", "ExpandCollapse"):
            setattr(self.uia, "IUIAutomation" + name + "Pattern", object())
        gen = types.ModuleType("comtypes.gen")
        gen.UIAutomationClient = self.uia
        comtypes = types.ModuleType("comtypes")
        comtypes.gen = gen
        self.modules = patch.dict(sys.modules, {"comtypes": comtypes, "comtypes.gen": gen,
                                                "comtypes.gen.UIAutomationClient": self.uia})
        self.modules.start()
        self.addCleanup(self.modules.stop)
        self.activate = method("uia_adapter.py", "activate")
        self.el = Mock(CurrentIsEnabled=True)
        self.item = types.SimpleNamespace(handle=self.el)

    def test_invoke_raises_after_opening_does_not_repeat(self):
        invoked = Mock()
        invoked.QueryInterface.return_value.Invoke.side_effect = RuntimeError("provider response lost")
        self.el.GetCurrentPattern.side_effect = lambda pid: invoked if pid == 10000 else None
        self.assertEqual(self.activate(None, self.item), "unconfirmed")
        invoked.QueryInterface.return_value.Invoke.assert_called_once()
        self.assertEqual([c.args[0] for c in self.el.GetCurrentPattern.call_args_list], [10015, 10000])
        self.el.SetFocus.assert_not_called()

    def test_unsupported_patterns_only_focus(self):
        self.el.GetCurrentPattern.return_value = None
        self.assertEqual(self.activate(None, self.item), "focused")
        self.el.SetFocus.assert_called_once()

    def test_known_expandable_uses_one_expand_action(self):
        self.item.states = ["collapsed"]
        action = Mock()
        self.el.GetCurrentPattern.side_effect = lambda pid: action if pid == 10005 else None
        self.assertEqual(self.activate(None, self.item), "invoke")
        action.QueryInterface.return_value.Expand.assert_called_once()
        self.el.GetCurrentPattern.assert_called_once_with(10005)

    def test_disabled_never_activated(self):
        self.el.CurrentIsEnabled = False
        self.assertEqual(self.activate(None, self.item), "disabled")
        self.el.GetCurrentPattern.assert_not_called()
        self.el.SetFocus.assert_not_called()

    def test_pattern_lookup_failure_can_try_next(self):
        invoked = Mock()
        def pattern(pid):
            if pid == 10015:
                raise RuntimeError("unsupported")
            return invoked if pid == 10000 else None
        self.el.GetCurrentPattern.side_effect = pattern
        self.assertEqual(self.activate(None, self.item), "invoke")
        invoked.QueryInterface.return_value.Invoke.assert_called_once()

    def test_legacy_default_action_only_when_advertised(self):
        legacy = Mock()
        action = legacy.QueryInterface.return_value
        action.CurrentDefaultAction = "Press"
        self.el.GetCurrentPattern.side_effect = lambda pid: legacy if pid == 10018 else None
        self.assertEqual(self.activate(None, self.item), "invoke")
        action.DoDefaultAction.assert_called_once()

    def test_menu_items_exclude_hidden_disabled_and_stale(self):
        visible = Mock(CurrentIsOffscreen=False, CurrentIsEnabled=True)
        hidden = Mock(CurrentIsOffscreen=True, CurrentIsEnabled=True)
        disabled = Mock(CurrentIsOffscreen=False, CurrentIsEnabled=False)
        reader = Mock()
        reader._visible_enabled = method("uia_adapter.py", "_visible_enabled")
        menu = Mock()
        menu.FindAll.return_value.Length = 3
        menu.FindAll.return_value.GetElement.side_effect = [hidden, disabled, visible]
        self.assertEqual(method("uia_adapter.py", "wa_menu_items")(reader, menu), [visible])


if __name__ == "__main__":
    unittest.main()
