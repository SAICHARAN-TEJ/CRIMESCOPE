#!/usr/bin/env python3
"""
Makes customer licences. For the seller only. Needs PyJWT and cryptography.

    python scripts/licence.py new-key  D:/safe/place/seller.licence-key.pem
    python scripts/licence.py issue    D:/safe/place/seller.licence-key.pem \\
        --customer "Example & Partners" --plan team --people 8 --days 365

new-key is needed once. It writes the public half into the app, so rebuild the images
afterwards. Keep the private key offline and backed up: whoever has it can make licences,
and without it none of your customers can renew.
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

PUBLIC = Path(__file__).resolve().parents[1] / "backend" / "app" / "core" / "licence.pub"


def new_key(private: Path, public: Path = PUBLIC) -> None:
    if public.exists():
        sys.exit(f"{public} exists. Replacing it would end every licence made so far.")
    key = Ed25519PrivateKey.generate()
    # "x" refuses to overwrite, 0o600 keeps other users out where the system supports it.
    with open(os.open(private, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
        f.write(key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        ))
    public.write_bytes(key.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    ))


def issue(private: Path, customer: str, plan: str, people: int, days: int) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {"aud": "crimescope-licence", "sub": customer, "plan": plan, "seats": people,
         "iat": now, "exp": now + timedelta(days=days)},
        private.read_text(), algorithm="EdDSA",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("new-key").add_argument("private", type=Path)
    make = commands.add_parser("issue")
    make.add_argument("private", type=Path)
    make.add_argument("--customer", required=True)
    make.add_argument("--plan", choices=["team", "enterprise"], required=True)
    make.add_argument("--people", type=int, required=True)
    make.add_argument("--days", type=int, default=365)
    a = parser.parse_args()
    if a.command == "new-key":
        new_key(a.private)
        print(f"Private key: {a.private}. Back it up and keep it offline.\nPublic key: {PUBLIC}. Commit it.")
    else:
        print("LICENCE_KEY=" + issue(a.private, a.customer, a.plan, a.people, a.days))


if __name__ == "__main__":
    main()
