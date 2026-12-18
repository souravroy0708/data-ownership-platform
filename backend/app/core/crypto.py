"""Per-record envelope encryption (AES-256-GCM, one data key per record).

* Each record gets a fresh random 256-bit data key (DEK).
* The DEK is wrapped by the master key in the key store; only the wrapped form is stored.
* Ciphertexts are bound to their record (and file) id through GCM associated data, so a
  ciphertext copied onto another row will not decrypt.
* Requesters never receive keys. The server decrypts on their behalf only while an
  active access grant exists, so access can always be revoked.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.keystore import get_key_store

NONCE_LEN = 12
FORMAT_VERSION = b"\x01"


@dataclass(frozen=True)
class WrappedKey:
    wrapped: bytes
    key_id: str


def new_record_key(record_id: str) -> tuple[bytes, WrappedKey]:
    dek = AESGCM.generate_key(bit_length=256)
    ks = get_key_store()
    return dek, WrappedKey(ks.wrap(dek, context=record_id), ks.key_id)


def unwrap_record_key(record_id: str, wrapped: bytes, key_id: str) -> bytes:
    return get_key_store().unwrap(wrapped, context=record_id, key_id=key_id)


def encrypt_bytes(dek: bytes, plaintext: bytes, aad: str) -> bytes:
    nonce = os.urandom(NONCE_LEN)
    return FORMAT_VERSION + nonce + AESGCM(dek).encrypt(nonce, plaintext, aad.encode())


def decrypt_bytes(dek: bytes, blob: bytes, aad: str) -> bytes:
    if blob[:1] != FORMAT_VERSION:
        raise ValueError("Unsupported ciphertext format")
    nonce = blob[1 : 1 + NONCE_LEN]
    return AESGCM(dek).decrypt(nonce, blob[1 + NONCE_LEN :], aad.encode())


def encrypt_json(dek: bytes, data: dict[str, Any], aad: str) -> bytes:
    return encrypt_bytes(dek, json.dumps(data, separators=(",", ":")).encode(), aad)


def decrypt_json(dek: bytes, blob: bytes, aad: str) -> dict[str, Any]:
    return json.loads(decrypt_bytes(dek, blob, aad))
