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
                return b'{"version": "9.0.0", "url": "https://github.com/TechVisionGh/kasa-screen-reader/releases/download/v9.0.0/KasaSetup-9.0.0-x64.exe", "sha256": "' + b"a" * 64 + b'"}'

        from unittest import mock
        from kasa_sr.core import arch
        arch_patch = mock.patch.object(arch, "build_arch", return_value="x64")  # this feed lists only x64
        arch_patch.start()
        self.addCleanup(arch_patch.stop)
        real = urllib.request.urlopen
        urllib.request.urlopen = lambda req, timeout=0: (seen.update(url=req.full_url), Resp())[1]
        try:
            info = updater.check("0.17.0")
        finally:
            urllib.request.urlopen = real
        self.assertEqual(info.version, "9.0.0")
        self.assertEqual(seen["url"], "https://api.github.com/repos/TechVisionGh/kasa-screen-reader/contents/"
                                      "version.json?ref=main")

    def test_falls_back_to_the_plain_file(self):
        import urllib.request
        from unittest import mock
        from kasa_sr.core import arch, updater
        body = (b'{"version": "9.0.0", "url": "https://github.com/TechVisionGh/kasa-screen-reader/releases/download/'
                b'v9.0.0/KasaSetup-9.0.0-x64.exe", "sha256": "' + b"a" * 64 + b'"}')
        urls = []

        class Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self, n):
                return body

        def opener(req, timeout=0):
            urls.append(req.full_url)
            if "api.github.com" in req.full_url:
                raise OSError("rate limited")
            return Resp()

        with mock.patch.object(arch, "build_arch", return_value="x64"), \
                mock.patch.object(urllib.request, "urlopen", opener):
            info = updater.check("0.17.0")
        self.assertEqual(info.version, "9.0.0")
        self.assertIn("version.json?t=", urls[-1])


class TestResumableDownload(unittest.TestCase):
    def test_resumes_after_a_drop_and_tries_a_mirror(self):
        import hashlib, io, os
        from kasa_sr.core import updater
        data = bytes(range(256)) * 2000
        url = "https://raw.githubusercontent.com/o/r/abcdef1/releases/k.exe"
        info = updater.UpdateInfo("9.9.9", url, hashlib.sha256(data).hexdigest())
        calls = []

        class Resp(io.BytesIO):
            def __init__(self, body, status, length, fail_after=None):
                super().__init__(body)
                self.status, self.headers, self.fail_after = status, {"Content-Length": str(length)}, fail_after
                self.sent = 0

            def read(self, n=-1):
                if self.fail_after is not None and self.sent >= self.fail_after:
                    raise TimeoutError("The read operation timed out")
                chunk = super().read(n)
                self.sent += len(chunk)
                return chunk

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def opener(req, timeout):
            calls.append((req.full_url, req.headers.get("Range")))
            if len(calls) == 1:
                return Resp(data, 200, len(data), fail_after=100000)
            start = int(req.headers["Range"].split("=")[1].rstrip("-"))
            response = Resp(data[start:], 206, len(data) - start)
            response.headers["Content-Range"] = f"bytes {start}-{len(data)-1}/{len(data)}"
            return response

        from unittest import mock
        with mock.patch.object(updater.time, "sleep", lambda s: None):
            path = updater.download(info, opener=opener)
        with open(path, "rb") as f:
            self.assertEqual(f.read(), data)
        os.remove(path)
        self.assertIsNone(calls[0][1])
        self.assertTrue(calls[1][0].startswith("https://cdn.jsdelivr.net/gh/o/r@abcdef1/"))
        self.assertTrue(calls[1][1].startswith("bytes="))

    def test_mirrors(self):
        from kasa_sr.core.updater import mirror_urls
        self.assertEqual(len(mirror_urls("https://raw.githubusercontent.com/o/r/abc1234/x.exe")), 3)
        self.assertEqual(mirror_urls("https://example.com/x.exe"), ["https://example.com/x.exe"])


class TestBetaChannel(unittest.TestCase):
    """Beta testers get every release; everyone else gets the stable ones."""

    def _check(self, stable, beta, use_beta):
        from unittest import mock
        from kasa_sr.core import arch, updater

        def fake(url, current, timeout):
            v = beta if "beta.json" in url else stable
            if v is None:
                raise OSError("404")
            return updater.UpdateInfo(v, f"https://github.com/TechVisionGh/kasa-screen-reader/releases/download/"
                                         f"v{v}/KasaSetup-{v}-x64.exe", "a" * 64)
        with mock.patch.object(updater, "_fetch", side_effect=fake), \
             mock.patch.object(arch, "build_arch", return_value="x64"):
            info = updater.check("0.55.100", beta=use_beta)
        return info.version if info else None

    def test_stable_users_ignore_the_beta(self):
        self.assertEqual(self._check("0.55.101", "0.55.105", False), "0.55.101")

    def test_beta_users_get_the_newest(self):
        self.assertEqual(self._check("0.55.101", "0.55.105", True), "0.55.105")
        self.assertEqual(self._check("0.55.106", "0.55.105", True), "0.55.106")

    def test_no_beta_file_yet(self):
        self.assertEqual(self._check("0.55.101", None, True), "0.55.101")

    def test_beta_is_available_even_if_stable_feed_is_unreachable(self):
        self.assertEqual(self._check(None, "0.55.105", True), "0.55.105")

    def test_both_unreachable_still_reports_an_error(self):
        with self.assertRaises(OSError):
            self._check(None, None, True)
