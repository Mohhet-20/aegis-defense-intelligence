"""Verify an AEGIS audit checkpoint's signature offline, without the server.

    python scripts/verify_audit_checkpoint.py checkpoint.json [--public-key KEY]

KEY is the base64url Ed25519 public key from GET /api/v1/audit/checkpoint/public-key,
kept separately from the checkpoint. Without --public-key, the key embedded in the
checkpoint is used: that only proves the file was not altered since it was signed, not
WHO signed it, so pin the key for a real check. Exit status 0 = valid signature.

This proves the checkpoint is genuine. To check that the audit history up to its link is
unchanged, POST the same file to /api/v1/audit/checkpoint/verify on the server.
"""
from __future__ import annotations

import argparse
import base64
import json
import sys
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

SIGNED_FIELDS = ("version", "algorithm", "chain_key", "head_seq", "head_hash", "issued_at", "key_id")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def check(checkpoint: dict, public_key_b64: str) -> tuple[bool, str]:
    missing = [k for k in (*SIGNED_FIELDS, "signature") if k not in checkpoint]
    if missing:
        return False, f"not a checkpoint: missing {', '.join(missing)}"
    if checkpoint["algorithm"] != "Ed25519":
        return False, f"unsupported algorithm {checkpoint['algorithm']!r}"
    message = json.dumps({k: checkpoint[k] for k in SIGNED_FIELDS}, sort_keys=True, separators=(",", ":")).encode()
    try:
        Ed25519PublicKey.from_public_bytes(_unb64(public_key_b64)).verify(_unb64(checkpoint["signature"]), message)
    except (InvalidSignature, ValueError):
        return False, "INVALID signature: altered, or signed with a different key"
    return True, (f"valid signature: chain {checkpoint['chain_key']} link {checkpoint['head_seq']} "
                  f"hash {checkpoint['head_hash'][:16]}... at {checkpoint['issued_at']} (key {checkpoint['key_id']})")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("checkpoint", type=Path)
    ap.add_argument("--public-key", help="pinned base64url Ed25519 public key (recommended)")
    args = ap.parse_args(argv)
    checkpoint = json.loads(args.checkpoint.read_text(encoding="utf-8"))
    key = args.public_key or checkpoint.get("public_key", "")
    if not args.public_key:
        print("note: no --public-key given; using the key inside the file (proves integrity, not origin)")
    ok, message = check(checkpoint, key)
    print(message)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
