"""0.56.82: the WhatsApp arrow safety net froze focus tracking 31 times (5 to 10 s each) on 26 December. It now
reads rows with one cached call per level, never searches the whole window, and stops at a time limit."""
import inspect
import unittest

from kasa_sr.platform_win import runtime


class SafetyNetBudget(unittest.TestCase):
    def test_bounded_and_cached(self):
        rt = runtime.KasaRuntime if hasattr(runtime, "KasaRuntime") else None
        source = inspect.getsource(runtime)
        start = source.index("def _wa_back_to_messages")
        body = source[start:source.index("def _say_editing_key")]
        self.assertIn("FindAllBuildCache", body)
        self.assertNotIn("top.FindAll(4", body)
        self.assertIn("deadline", body)
        self.assertIn("50032", body)  # never the whole window
        budget = [v for k, v in vars(rt).items() if k == "WA_BACK_BUDGET_S"] if rt else []
        if budget:
            self.assertLessEqual(budget[0], 1.0)

    def test_budget_is_under_the_watchdog_limit(self):
        source = inspect.getsource(runtime)
        self.assertIn("WA_BACK_BUDGET_S = 0.8", source)


if __name__ == "__main__":
    unittest.main()
