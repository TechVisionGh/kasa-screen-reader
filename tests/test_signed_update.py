import base64
import copy
import importlib.util
import io
import json
from pathlib import Path
import unittest
from unittest import mock

from kasa_sr.core import arch, updater, update_signature

spec = importlib.util.spec_from_file_location("sign_update",
    Path(__file__).resolve().parents[1] / "scripts" / "sign_update.py")
signer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(signer)


class SignedUpdate(unittest.TestCase):
    def setUp(self):
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        key = Ed25519PrivateKey.generate()
        self.secret = base64.b64encode(key.private_bytes_raw()).decode()
        self.public = base64.b64encode(key.public_key().public_bytes_raw()).decode()
        stem = "https://github.com/TechVisionGh/kasa-screen-reader/releases/download/v1.0.0/KasaSetup-1.0.0"
        self.feed = {"version": "1.0.0", "url": stem + "-x64.exe", "sha256": "a" * 64,
                     "notes": "Security update", "x86": {"url": stem + "-x86.exe", "sha256": "b" * 64}}
        self.signed = signer.sign(self.feed, self.secret, self.public)

    def check_feed(self, manifest, architecture="x64", current="0.55.105"):
        with mock.patch.object(update_signature, "PUBLIC_KEY", self.public), \
             mock.patch.object(arch, "build_arch", return_value=architecture), \
             mock.patch.object(updater.urllib.request, "urlopen",
                               return_value=io.BytesIO(json.dumps(manifest).encode())):
            return updater.check(current)

    def test_trusted_update_both_architectures(self):
        self.assertEqual(self.check_feed(self.signed).sha256, "a" * 64)
        self.assertEqual(self.check_feed(self.signed, "x86").sha256, "b" * 64)

    def test_tampering_any_field_fails(self):
        for field, value in (("version", "1.0.1"), ("sha256", "c" * 64),
                             ("notes", "injected prompt"), ("url", "https://other.example/file.exe"),
                             ("x86", {"sha256": "c" * 64})):
            with self.subTest(field=field):
                altered = dict(self.signed, **{field: value})
                self.assertIsNone(self.check_feed(altered))

    def test_missing_or_wrong_signature_never_falls_back(self):
        self.assertIsNone(self.check_feed(self.feed))
        self.assertIsNone(self.check_feed(dict(self.signed, signature="AAAA")))
        with self.assertRaises(ValueError):
            signer.sign(self.feed, self.secret, base64.b64encode(b"x" * 32).decode())

    def test_signed_rollback_and_wrong_architecture_rejected(self):
        self.assertIsNone(self.check_feed(self.signed, current="1.0.1"))
        bad = copy.deepcopy(self.feed)
        bad["x86"]["url"] = bad["url"]
        self.assertIsNone(self.check_feed(signer.sign(bad, self.secret, self.public), "x86"))

    def test_legacy_can_receive_first_signed_transition(self):
        self.assertTrue(update_signature.authenticate(self.signed, ""))
        self.assertTrue(update_signature.authenticate(self.feed, ""))


if __name__ == "__main__":
    unittest.main()
