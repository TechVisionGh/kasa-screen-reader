"""Kasa Academy: every key taught is real, every question has one right answer, progress and typing are checked."""
import re
import tempfile
import unittest
from pathlib import Path

from kasa_sr.core import academy as a
from kasa_sr.core.input_manager import InputManager
from kasa_sr.core.lessons import LessonRun

_WORDS = {"control": "ctrl", "comma": ",", "period": ".", "page up": "pageup", "page down": "pagedown",
          "down arrow": "down", "up arrow": "up", "left arrow": "left", "right arrow": "right"}
_KEY = r"(?:Control|Alt|Shift|Page Up|Page Down|Down Arrow|Up Arrow|Left Arrow|Right Arrow|Backspace|Space|Tab|" \
       r"Comma|Period|Enter|F\d+|[A-Z0-9]\b)"
_PHRASE = re.compile(r"Kasa(?: plus " + _KEY + r")+")


def all_text():
    for course in a.COURSES:
        yield course.about
        for unit in course.units:
            yield from unit.teach
            yield unit.recap
            for q in unit.quiz:
                yield q.ask
                yield q.choices[q.right]  # wrong answers may name keys that do not exist
                yield q.why
            if unit.practice:
                yield unit.practice.intro
                yield unit.practice.outro
                for step in unit.practice.steps:
                    yield step.say


class EveryKeyIsReal(unittest.TestCase):
    def test_every_kasa_key_in_the_academy_does_something(self):
        bindings = InputManager().bindings
        missing = set()
        for text in all_text():
            for phrase in _PHRASE.findall(text):
                parts = [_WORDS.get(p.lower(), p.lower()) for p in phrase.split(" plus ")[1:]]
                if parts[-1] in ("ctrl", "alt", "shift"):
                    continue  # "Kasa plus Control and a number": the key is named in words after it
                mods = [m for m in ("ctrl", "alt", "shift") if m in parts[:-1]]
                gesture = "+".join(["kasa"] + mods + [parts[-1]])
                if gesture not in bindings and gesture != "kasa+alt+shift+z":  # REAPER's layer key
                    missing.add(phrase)
        self.assertEqual(missing, set())

    def test_practice_commands_exist(self):
        commands = {b.command for b in InputManager().bindings.values()}
        for course in a.COURSES:
            for unit in course.units:
                for step in (unit.practice.steps if unit.practice else ()):
                    for token in step.expect:
                        if token.startswith("cmd:"):
                            self.assertIn(token[4:], commands, unit.id)


class Courses(unittest.TestCase):
    def test_shape(self):
        self.assertGreaterEqual(len(a.COURSES), 8)
        ids = [u.id for _, u in a.all_units()]
        self.assertEqual(len(ids), len(set(ids)), "unit ids are unique")
        self.assertEqual([u.id for u in a.COURSES[0].units[:20]], [f"start-{i:02d}" for i in range(1, 21)])
        self.assertEqual(a.COURSES[0].units[20].id, "start-progress")
        for course in a.COURSES:
            for unit in course.units:
                for q in unit.quiz:
                    self.assertTrue(0 <= q.right < len(q.choices), q.ask)
                    self.assertEqual(len(set(q.choices)), len(q.choices), q.ask)
                self.assertTrue(unit.teach, unit.id)

    def test_whatsapp_long_group_lesson_preserved(self):
        course = next(c for c in a.COURSES if c.id == "messages")
        lesson = next(u for u in course.units if u.id == "msg-03")
        spoken = lesson.speech()
        self.assertIn("Up and Down Arrow", spoken)
        self.assertIn("Read more", spoken)

    def test_kasa_browser_course_is_up_to_date(self):
        course = next(c for c in a.COURSES if c.id == "kasa-browser")
        self.assertEqual([u.id for u in course.units[:20]], [f"kb-{i:02d}" for i in range(1, 21)])
        self.assertTrue(all(u.quiz for u in course.units))
        spoken = " ".join(u.speech() for u in course.units)
        for command in ("Control plus Shift plus T", "Control plus Shift plus F9",
                        "Control plus Shift plus B", "Control plus Shift plus A",
                        "Control plus Shift plus X", "Control plus Alt plus R", "Control plus F",
                        "Control plus Shift plus C", "Control plus Shift plus S", "Control plus Alt plus M", "Control plus H",
                        "Control plus Shift plus Delete", "Control plus Alt plus V", "Control plus Shift plus F8", "Browser command guide"):
            self.assertIn(command, spoken)
        self.assertIn("not every Chrome, Edge or Firefox extension", spoken)
        self.assertIn("does not automatically describe", spoken)

    def test_most_lessons_are_more_than_reading(self):
        units = [u for _, u in a.all_units()]
        self.assertGreater(sum(1 for u in units if u.parts()) / len(units), 0.8)

    def test_unit_text_tells_you_what_to_do(self):
        unit = a.COURSES[1].units[0]
        lines = unit.lines()
        self.assertEqual(lines[0], unit.title)
        self.assertTrue(any("typing practice" in x for x in lines))
        self.assertNotIn("\n", unit.speech())


class Typing(unittest.TestCase):
    def test_scores(self):
        r = a.score_typing("the water", "the water", 3)
        self.assertEqual(r.accuracy, 1.0)
        self.assertIn("Perfect", a.typing_feedback(r, 1))
        r = a.score_typing("the water", "teh water", 3)
        self.assertFalse(r.passed)
        self.assertEqual(r.wrong, [("the", "teh")])
        self.assertIn("spelled t, h, e", a.typing_feedback(r, 1))
        self.assertIn("move on", a.typing_feedback(r, 3))

    def test_letter_drills_are_spelled(self):
        self.assertEqual(a.spoken_line("fj f", letters=True), "f, j, space, f")
        self.assertIn("at sign", a.spoken_line("ama@example.com"))


class WindowsChecks(unittest.TestCase):
    def test_front_kinds(self):
        self.assertIn("front:notepad", a.front_tokens("Notepad", "Untitled - Notepad"))
        self.assertIn("front:explorer", a.front_tokens("CabinetWClass", "Documents"))
        self.assertIn("front:academy", a.front_tokens("WindowsForms10", "Kasa Academy"))
        self.assertEqual(a.front_tokens("Chrome_WidgetWin_1", "My bank"), set())

    def test_window_steps_ignore_keys(self):
        lesson = a.COURSES[2].units[0].practice
        run = LessonRun(lesson, lambda c: None)
        run.start()
        self.assertIsNone(run.feed(["nav:13"]))       # Enter in the Start menu is not a wrong key
        self.assertIsNone(run.feed(["nav:13"]))
        self.assertIn("Well done", run.feed({"front:notepad"}))
        self.assertTrue(run.finished)


class ProgressTests(unittest.TestCase):
    def setUp(self):
        self.path = Path(tempfile.mkdtemp()) / "academy.json"

    def test_finishing_and_carrying_on(self):
        p = a.Progress(self.path)
        self.assertEqual(p.next_unit(), (0, 0))
        first = a.COURSES[0].units[0]
        p.mark(first.id, "quiz", 1.0)
        if "practice" in first.parts():
            p.mark(first.id, "practice")
        self.assertTrue(p.finished(first))
        self.assertIn("(done)", p.label(0, first))
        self.assertEqual(a.Progress(self.path).next_unit(), (0, 1))   # saved, and carries on after it
        self.assertIn("1 of", a.Progress(self.path).summary())

    def test_a_failed_quiz_is_not_done(self):
        p = a.Progress(self.path)
        unit = a.COURSES[0].units[1]
        p.mark(unit.id, "quiz", 0.33)
        self.assertFalse(p.finished(unit))
        self.assertIn("(started)", p.label(1, unit))

    def test_certificate_and_window_data(self):
        text = a.certificate_text("Ama Mensah", a.COURSES[1], when=0)
        self.assertIn("Ama Mensah", text)
        self.assertIn("Keyboard and typing", text)
        data = a.window_data(a.Progress(self.path))
        self.assertEqual(len(data["units"]), len(a.COURSES))
        self.assertEqual(len(data["texts"][0]), 21)


class WindowScripts(unittest.TestCase):
    def test_typed_lines_are_decoded(self):
        from kasa_sr.platform_win.academy_window import ACADEMY_SCRIPT, typed_text
        self.assertEqual(typed_text("TYPED 2500 aGVsbG8="), (2.5, "hello"))
        self.assertIsNone(typed_text("AGAIN"))
        for word in ("UNIT", "READ", "TOGGLE", "PRACTISE", "QUIZ", "NEXT", "PROGRESS", "CLOSED"):
            self.assertIn(word, ACADEMY_SCRIPT)


if __name__ == "__main__":
    unittest.main()


class RealWindows(unittest.TestCase):
    @unittest.skipUnless(__import__("sys").platform == "win32", "requires Windows Forms")
    def test_academy_window_builds_and_reports(self):
        import os
        import subprocess
        from kasa_sr.platform_win import academy_window as aw
        from kasa_sr.platform_win.settings_dialog import powershell_file_command, script_file
        data = a.window_data(a.Progress(Path(tempfile.mkdtemp()) / "p.json"))
        data["start"] = [0, 0]
        state = aw.StateFile("kasa-academy-test-state.json")
        script = aw.ACADEMY_SCRIPT.replace("[void]$f.ShowDialog()", """
            $c.SelectedIndex = 1
            if ($u.Items.Count -lt 1) { throw 'no lessons' }
            $u.SelectedIndex = 1
            if ($r.Lines.Count -lt 3) { throw 'no lesson text' }
            [Windows.Forms.Control].GetMethod('OnClick', [Reflection.BindingFlags]'Instance,NonPublic').Invoke($prac, @([EventArgs]::Empty))
            $f.Dispose()
        """)
        env = dict(os.environ, KASA_ACADEMY_DATA=aw.write_data(data), KASA_ACADEMY_STATE=state.path)
        out = subprocess.run(powershell_file_command(script_file(script, "kasa_academy_test")), env=env,
                             capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("COURSE 1", out.stdout)
        self.assertIn("UNIT 1 1", out.stdout)
        self.assertIn("PRACTISE", out.stdout)

    @unittest.skipUnless(__import__("sys").platform == "win32", "requires Windows Forms")
    def test_typing_window_sends_what_was_typed(self):
        import os
        import subprocess
        from kasa_sr.platform_win import academy_window as aw
        from kasa_sr.platform_win.settings_dialog import powershell_file_command, script_file
        state = aw.StateFile("kasa-academy-test-typing.json")
        script = aw.TYPING_SCRIPT.replace("[void]$f.ShowDialog()", """
            $box.Text = 'fff jjj'
            $e = [Windows.Forms.KeyEventArgs]::new([Windows.Forms.Keys]::Return)
            $m = [Windows.Forms.Control].GetMethod('OnKeyDown', [Reflection.BindingFlags]'Instance,NonPublic')
            $m.Invoke($box, [object[]]@($e.psobject.BaseObject))
            $f.Dispose()
        """)
        env = dict(os.environ, KASA_ACADEMY_STATE=state.path)
        out = subprocess.run(powershell_file_command(script_file(script, "kasa_typing_test")), env=env,
                             capture_output=True, encoding="utf-8", timeout=60)
        self.assertEqual(out.returncode, 0, out.stderr)
        lines = [x for x in out.stdout.splitlines() if x.startswith("TYPED")]
        self.assertTrue(lines, f"no typed line. Output: {out.stdout!r}. Errors: {out.stderr[-1500:]!r}")
        line = lines[0]
        self.assertEqual(aw.typed_text(line)[1], "fff jjj")


class Changelog(unittest.TestCase):
    def test_every_version_is_documented_and_dated(self):
        from kasa_sr.core import whats_new
        missing = [v for v in whats_new.WHATS_NEW if v not in whats_new.RELEASE_DATES]
        self.assertEqual(missing, [], "run python scripts/make_changelog.py")
        root = Path(__file__).resolve().parents[1]
        self.assertEqual((root / "docs" / "CHANGELOG.md").read_text(encoding="utf-8"), whats_new.changelog_markdown(),
                         "docs/CHANGELOG.md is out of date: run python scripts/make_changelog.py")

    def test_history_runs_oldest_to_newest(self):
        from kasa_sr.core import whats_new
        from kasa_sr.platform_win.academy_window import whats_new_data
        versions = [v for v, _, _ in whats_new.history()]
        self.assertEqual(versions, sorted(versions, key=whats_new.version_key))
        data = whats_new_data()
        self.assertEqual(data["start"], len(data["items"]) - 1)   # opens on the newest
        self.assertEqual(whats_new.spoken_date("2026-12-25"), "25 December 2026")
