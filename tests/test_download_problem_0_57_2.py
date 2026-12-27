"""Friends could not update or download natural voices (27 December): Kasa now says why."""
import errno
import unittest
import urllib.error

from kasa_sr.platform_win.runtime import download_problem


class Reasons(unittest.TestCase):
    def test_each_failure_has_its_own_words(self):
        self.assertIn("refused", download_problem(urllib.error.HTTPError("u", 403, "x", {}, None)))
        self.assertIn("busy", download_problem(urllib.error.HTTPError("u", 429, "x", {}, None)))
        self.assertIn("could not reach", download_problem(urllib.error.URLError("no route")))
        self.assertIn("date and time", download_problem(urllib.error.URLError("CERTIFICATE_VERIFY_FAILED")))
        self.assertIn("disk is full", download_problem(OSError(errno.ENOSPC, "full")))
        self.assertIn("antivirus", download_problem(PermissionError(13, "denied")))
        self.assertIn("timed out", download_problem(TimeoutError()))
