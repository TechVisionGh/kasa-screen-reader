import sqlite3
import unittest

from kasa_sr.core.models import AccessibleNode, Role, SemanticOrigin
from kasa_sr.core.security import SecurityManager
from kasa_sr.enterprise.access_db import AccessDatabaseNavigator, AccessFieldMeta
from kasa_sr.enterprise.terminal_ide import BlockKind, DiagnosticItem, TerminalReviewBuffer, VSCodeIDEIntegration


class TestTerminalAndAccess(unittest.TestCase):
    def test_terminal_flood_error_review_and_unfinished_command_preservation(self) -> None:
        sec = SecurityManager()
        term = TerminalReviewBuffer(sec, max_logical_lines=500, terminal_width=40)

        # Unfinished command with punctuation
        term.set_input_state('python3 -c "print(1/0)" --verbose', caret_pos=18)
        # Run and flood 1,200 lines so history truncates cleanly
        term.append_output_lines([f"PS C:\\work> python3 -c \"print(1/0)\""], verified_exit_code=1)
        term.append_output_lines(["ZeroDivisionError: division by zero"])
        flood = [f"log line {i}" for i in range(1200)]
        term.append_output_lines(flood)

        self.assertEqual(len(term.logical_lines), 500)
        self.assertIn("Partial host history", term.history_coverage_notice())
        err_blk = term.navigate_block(BlockKind.ERROR)
        self.assertIsNotNone(err_blk)
        self.assertIn("ZeroDivisionError", err_blk.logical_lines[0])

        # Return to exact input position without disturbing unfinished command
        buf, caret = term.return_to_input()
        self.assertEqual(buf, 'python3 -c "print(1/0)" --verbose')
        self.assertEqual(caret, 18)

        # Password prompt suppressed
        self.assertEqual(term.set_input_state("MySecret123!", 12, is_password_prompt=True), "[Protected input suppressed]")
        self.assertEqual(term.return_to_input(), ("", 0))

    def test_terminal_retains_all_review_lines_while_limiting_live_speech(self) -> None:
        from types import SimpleNamespace
        from unittest.mock import Mock
        from kasa_sr.platform_win.runtime import WindowsRuntime

        terminal = TerminalReviewBuffer(SecurityManager())
        speech = Mock()
        runtime = WindowsRuntime.__new__(WindowsRuntime)
        runtime.sr = SimpleNamespace(terminal=terminal, speech=speech)
        runtime._focus_state = lambda: (False, True)
        runtime._terminal_lines = ["previous prompt"]
        scope = ("native", 10, "pane")
        terminal.bind_scope(scope)
        runtime._terminal_review_scope = lambda: scope
        output = [f"output {i}" for i in range(25)] + ["next prompt"]
        reader = Mock(visible_text=Mock(return_value="\n".join(output)), read_caret=Mock(return_value="next prompt"))
        runtime._check_terminal(reader)
        self.assertEqual(terminal.history_snapshot(), (1, output[:-1]))
        self.assertEqual(speech.speak.call_args.args[0].splitlines(),
                         ["25 new lines. Last lines:"] + output[10:-1])

    def test_terminal_keeps_output_matching_prompt_above_the_caret(self) -> None:
        from kasa_sr.core.screen_diff import new_lines

        self.assertEqual(new_lines([], ["prompt>", "result", "prompt>", ""], typed_line="prompt>"),
                         ["prompt>", "result"])

    def test_terminal_bounds_output_blocks_and_updates_progress_in_place(self) -> None:
        terminal = TerminalReviewBuffer(SecurityManager(), max_logical_lines=3)
        terminal.append_output_lines(["one", "two", "three", "four"])
        block = terminal.navigate_block(BlockKind.OUTPUT)
        self.assertEqual((block.start_logical_line, block.logical_lines), (2, ["two", "three", "four"]))
        terminal.append_output_lines(["updated"], is_progress_redraw=True)
        self.assertEqual(terminal.history_snapshot(), (2, ["two", "three", "updated"]))
        self.assertEqual(block.logical_lines[-1], "updated")
        terminal.append_output_lines([], is_progress_redraw=True)
        self.assertEqual(block.logical_lines[-1], "updated")

    def test_review_cursor_stays_on_same_line_when_older_output_expires(self) -> None:
        from kasa_sr.__main__ import KasaScreenReader

        sr = KasaScreenReader.__new__(KasaScreenReader)
        sr.terminal = TerminalReviewBuffer(SecurityManager(), max_logical_lines=3)
        sr.terminal.append_output_lines(["one", "two", "three"])
        self.assertEqual(sr._terminal_review(0), "three.")
        self.assertEqual(sr._terminal_review(-1), "two.")
        sr.terminal.append_output_lines(["four"])
        self.assertEqual(sr._terminal_review(1), "three.")

    def test_vscode_diagnostic_jump_and_return(self) -> None:
        ide = VSCodeIDEIntegration()
        ide.active_file = "main.py"
        ide.cursor_line = 10
        ide.cursor_column = 4
        ide.diagnostics.append(DiagnosticItem("db.py", 42, 9, "error", "Undefined variable 'conn'"))
        msg = ide.jump_to_diagnostic(0)
        self.assertIn("line 42, column 9", msg)
        self.assertEqual(ide.return_from_diagnostic(), ("main.py", 10, 4))

    def test_access_null_empty_zero_and_real_sqlite_query(self) -> None:
        nav = AccessDatabaseNavigator()
        cols = [
            AccessFieldMeta("ID", "AutoNumber", required=True),
            AccessFieldMeta("MiddleName", "Short Text"),
            AccessFieldMeta("Balance", "Currency"),
        ]
        nav.load_datasheet(cols, [[1, None, 0], [2, "", 150.25]])

        self.assertIn("NULL", nav.move_cell(0, 1))
        self.assertIn("0 (numeric zero)", nav.move_cell(0, 1))
        self.assertIn("empty string", nav.move_cell(1, -1))

        # Real SQLite execution + SQL error reporting
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE subscribers (id INTEGER PRIMARY KEY, phone TEXT, balance REAL)")
        conn.execute("INSERT INTO subscribers VALUES (1, '+233241234567', 0.0)")
        ok, msg = nav.execute_sqlite_query(conn, "SELECT id, phone, balance FROM subscribers")
        self.assertTrue(ok)
        self.assertIn("1 rows", msg)

        ok_err, err_msg = nav.execute_sqlite_query(conn, "SELEC * FROM subscribers")
        self.assertFalse(ok_err)
        self.assertIn("SQL Error at line 1", err_msg)

        # Custom Access form audit
        issues = nav.audit_custom_access_form([
            AccessibleNode("txt_custom_1", "", Role.EDIT, origin=SemanticOrigin.UIA),
            AccessibleNode("txt_custom_2", "", Role.EDIT, origin=SemanticOrigin.VENDOR_INTEGRATION),
        ])
        self.assertEqual(len(issues), 2)
        self.assertTrue(issues[0].requires_database_owner_fix)
        self.assertFalse(issues[1].requires_database_owner_fix)


if __name__ == "__main__":
    unittest.main()


class TestOfficeContext(unittest.TestCase):
    def test_active_sheet_cell_and_access_field(self):
        from types import SimpleNamespace as Object
        from kasa_sr.enterprise.office_com import office_context

        excel = Object(ActiveSheet=Object(Name="December"),
                       ActiveCell=Object(Address=lambda *_: "C4", Row=4, Column=3))
        self.assertEqual(office_context("excel", lambda: excel), "December. Cell C4. Row 4, column 3.")
        access = Object(Screen=Object(ActiveControl=Object(Name="AmountBox", ControlSource="Amount"),
                                      ActiveForm=Object(Name="Orders", CurrentRecord=7)))
        self.assertEqual(office_context("msaccess", lambda: access), "Orders. Field Amount. Record 7.")


    def test_access_datasheet_reports_field_without_open_form(self):
        from types import SimpleNamespace as Object
        from kasa_sr.enterprise.office_com import office_context
        access = Object(Screen=Object(ActiveControl=Object(Name="QtyBox", ControlSource="Quantity"),
                                      ActiveForm=None, ActiveDatasheet=Object(Name="Inventory", CurrentRecord=8)))
        self.assertEqual(office_context("msaccess", lambda: access), "Inventory. Field Quantity. Record 8.")
