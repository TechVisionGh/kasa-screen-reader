"""Sign a manifest with the release-only Ed25519 key; never print secret material."""
from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from kasa_sr.core.update_signature import PUBLIC_KEY, authenticate, payload


def sign(manifest: dict, secret: str, public_key: str) -> dict:
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    key = Ed25519PrivateKey.from_private_bytes(base64.b64decode(secret, validate=True))
    actual = base64.b64encode(key.public_key().public_bytes_raw()).decode("ascii")
    if not public_key or actual != public_key:
        raise ValueError("Release signing key does not match the pinned public key")
    signed = {k: v for k, v in manifest.items() if k != "signature"}
    signed["signature"] = base64.b64encode(key.sign(payload(signed))).decode("ascii")
    if not authenticate(signed, public_key):
        raise ValueError("Signed manifest did not verify")
    return signed


def main() -> None:
    path = Path(sys.argv[1])
    secret = os.environ.get("KASA_UPDATE_SIGNING_KEY", "")
    required = os.environ.get("KASA_REQUIRE_SIGNING", "") == "1"
    if not PUBLIC_KEY and not secret and not required:
        print("Legacy migration build: no signing pin configured.")
        return
    if not secret or not PUBLIC_KEY:
        raise SystemExit("Release signing is not fully configured; refusing to publish.")
    try:
        signed = sign(json.loads(path.read_text(encoding="utf-8")), secret, PUBLIC_KEY)
    except Exception:
        raise SystemExit("Manifest signing failed; refusing to publish.") from None
    path.write_text(json.dumps(signed, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
