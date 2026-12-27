"""The Eloquence helper's C# source must compile: a mistake in it would leave Kasa's main voice silent. On the
Windows CI runner, PowerShell compiles it (without loading Eloquence); elsewhere the test is skipped."""
import os
import re
import subprocess
import sys
import tempfile
import unittest

from kasa_sr.speech.eloquence import HOST_SCRIPT


@unittest.skipUnless(sys.platform == "win32", "needs Windows PowerShell")
class EciHostCompiles(unittest.TestCase):
    def test_source_compiles(self):
        source = re.search(r'\$src = @"\n(.*?)\n"@', HOST_SCRIPT, re.S).group(1)
        with tempfile.TemporaryDirectory() as tmp:
            cs = os.path.join(tmp, "host.cs")
            with open(cs, "w", encoding="utf-8") as f:
                f.write(source)
            script = (f"$ErrorActionPreference='Stop'; Add-Type -TypeDefinition ([IO.File]::ReadAllText('{cs}')) "
                      f"-OutputAssembly '{os.path.join(tmp, 'host.dll')}'; 'compiled'")
            done = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
                                  capture_output=True, text=True, timeout=120)
            self.assertIn("compiled", done.stdout, done.stderr[-2000:])


class EciHostReportsSoundStart(unittest.TestCase):
    def test_onset_line_is_sent_and_read(self):
        self.assertIn('Say("E " + request + " O " + onsetMs)', HOST_SCRIPT)
        import inspect
        from kasa_sr.speech import eloquence
        self.assertIn('event.startswith("O ")', inspect.getsource(eloquence))


if __name__ == "__main__":
    unittest.main()

