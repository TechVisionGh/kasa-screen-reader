"""Kasa add-ons: data only, checked strictly, applied to one program."""
import json
import tempfile
import unittest
from pathlib import Path

from kasa_sr.core.app_addons import AddonError, load_addons, parse_addon

GOOD = {"name": "My Shop labels", "version": "1.0", "author": "Tech Vision", "apps": ["MyShop.exe"],
        "labels": [{"automation_id": "btnSave", "say": "Save sale"}, {"name": "Button 12", "say": "Print receipt"},
                   {"name_pattern": "^img_\\d+$", "say": "Product picture"}],
        "silence": [{"name_pattern": "^Advertisement"}]}


class Addons(unittest.TestCase):
    def test_rules_apply_to_their_program_only(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "shop.kasa.json").write_text(json.dumps(GOOD), encoding="utf-8")
            addons, problems = load_addons(Path(folder))
        self.assertEqual(problems, [])
        self.assertEqual(addons.apply("myshop", "btnSave", "Button 3"), (False, "Save sale"))
        self.assertEqual(addons.apply("myshop", "", "Button 12"), (False, "Print receipt"))
        self.assertEqual(addons.apply("myshop", "", "img_44"), (False, "Product picture"))
        self.assertEqual(addons.apply("myshop", "", "Advertisement: buy now"), (True, None))
        self.assertEqual(addons.apply("notepad", "btnSave", "Button 3"), (False, None))

    def test_code_and_surprises_are_refused(self):
        for bad in ({**GOOD, "script": "import os"},
                    {**GOOD, "apps": []},
                    {**GOOD, "labels": [{"name": "x"}]},
                    {**GOOD, "labels": [{"name": "x", "automation_id": "y", "say": "z"}]},
                    {**GOOD, "silence": [{"name_pattern": "(a+)+$"}]},
                    {**GOOD, "silence": [{"name_pattern": "("}]}):
            with self.assertRaises(AddonError):
                parse_addon(json.dumps(bad))
        with self.assertRaises(AddonError):
            parse_addon("not json")

    def test_a_bad_file_does_not_stop_the_good_ones(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "good.kasa.json").write_text(json.dumps(GOOD), encoding="utf-8")
            Path(folder, "bad.kasa.json").write_text("{", encoding="utf-8")
            addons, problems = load_addons(Path(folder))
        self.assertEqual(len(addons.addons), 1)
        self.assertEqual(len(problems), 1)
        self.assertTrue(problems[0].startswith("bad.kasa.json"))


if __name__ == "__main__":
    unittest.main()


class AddonRegexSafetyTests(unittest.TestCase):
    """A shared add-on must not be able to freeze Kasa with a catastrophic (ReDoS) pattern."""

    def _addon(self, pattern):
        import json
        from kasa_sr.core.app_addons import parse_addon
        return parse_addon(json.dumps({"name": "t", "apps": ["x"],
                                       "labels": [{"name_pattern": pattern, "say": "y"}]}))

    def test_quantified_groups_are_refused(self):
        from kasa_sr.core.app_addons import AddonError
        for bad in ("(a+)+", "(ab)*", "(a|b)+", "(.*)*", "(x+){2,}", "a+*", "a*+", "a+{3}"):
            with self.assertRaises(AddonError, msg=bad):
                self._addon(bad)

    def test_normal_label_patterns_still_work(self):
        for ok in (r"^img_\d+$", "^Advertisement", ".*total.*", "[a-z]{2,5}", "(abc)?done", r"btn\d*"):
            self._addon(ok)  # must not raise

    def test_match_input_is_capped(self):
        from kasa_sr.core.app_addons import MAX_MATCH_INPUT, Rule
        import re
        rule = Rule(pattern=re.compile("x$"))
        # A huge name must not be fed whole to the engine; "x" past the cap is not matched.
        self.assertFalse(rule.matches("", "a" * MAX_MATCH_INPUT + "x"))
        self.assertTrue(rule.matches("", "a" * (MAX_MATCH_INPUT - 1) + "x"))
