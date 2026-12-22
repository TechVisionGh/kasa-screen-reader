"""Authenticate the complete update manifest, including both installer architectures.

The pinned public key is compiled into Kasa; the private key belongs only to
the release signer. An empty pin is the legacy migration configuration, not
a secure deployment. Never fetch a replacement key from an update feed.
"""
from __future__ import annotations

import base64
import json

# Set this to the base64 encoding of the 32-byte Ed25519 public key before
# publishing the transition build. The private key must never be committed.
PUBLIC_KEY = ""
DOMAIN = b"Kasa Screen Reader update manifest v1\0"


def payload(manifest: dict) -> bytes:
    fields = {k: v for k, v in manifest.items() if k != "signature"}
    return DOMAIN + json.dumps(fields, sort_keys=True, separators=(",", ":"),
                               ensure_ascii=True, allow_nan=False).encode("ascii")


def authenticate(manifest: dict, public_key: str | None = None) -> bool:
    """A pinned installation never accepts an unsigned or incorrectly signed feed."""
    key = PUBLIC_KEY if public_key is None else public_key
    if not isinstance(manifest, dict):
        return False
    if not key:
        # Explicit legacy configuration only. Never trust a supplied feed key.
        return True  # legacy HTTPS bridge may receive the first signed release
    try:
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
        public = Ed25519PublicKey.from_public_bytes(base64.b64decode(key, validate=True))
        signature = base64.b64decode(manifest["signature"], validate=True)
        public.verify(signature, payload(manifest))
        return True
    except Exception:
        # Missing crypto backend, malformed data and all verification failures
        # must block updates, not fall back to unsigned downloads.
        return False
