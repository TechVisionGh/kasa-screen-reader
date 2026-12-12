import unittest
from kasa_sr.core.updater import is_newer, parse_info


def test_version_compare():
    assert is_newer("0.15.0", "0.14.3") and is_newer("1.0", "0.99.9")
    assert not is_newer("0.14.3", "0.14.3") and not is_newer("0.9.0", "0.14.0")


def test_info_requires_https_and_fingerprint():
    good = {"version": "0.15.0", "url": "https://example.org/k.exe", "sha256": "a" * 64}
    assert parse_info(good).version == "0.15.0"
    assert parse_info({**good, "url": "http://example.org/k.exe"}) is None
    assert parse_info({**good, "sha256": "xyz"}) is None
    assert parse_info({"version": "1"}) is None


class TestFreshCheck(unittest.TestCase):
    def test_check_skips_the_cache(self):
        import urllib.request
        from kasa_sr.core import updater
        seen = {}

        class Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, n):
                return b'{"version": "9.0.0", "url": "https://x/y.exe", "sha256": "' + b"a" * 64 + b'"}'

        real = urllib.request.urlopen
        urllib.request.urlopen = lambda req, timeout=0: (seen.update(url=req.full_url), Resp())[1]
        try:
            info = updater.check("0.17.0")
        finally:
            urllib.request.urlopen = real
        self.assertEqual(info.version, "9.0.0")
        self.assertIn("version.json?t=", seen["url"])
