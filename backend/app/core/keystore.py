"""Key store: wraps and unwraps per-record data keys with the master key.

The master key never sits next to the data. In production use AWS KMS (or swap in
another managed KMS by implementing ``KeyStore``). The local key store is for
development and tests only.
"""

from __future__ import annotations

import base64
import os
from abc import ABC, abstractmethod
from functools import lru_cache

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import get_settings


class KeyStoreError(RuntimeError):
    pass


class KeyStore(ABC):
    """Envelope-encryption key encryption key (KEK) operations."""

    @property
    @abstractmethod
    def key_id(self) -> str: ...

    @abstractmethod
    def wrap(self, dek: bytes, context: str) -> bytes:
        """Encrypt a data key. ``context`` is bound as associated data."""

    @abstractmethod
    def unwrap(self, wrapped: bytes, context: str, key_id: str) -> bytes:
        """Decrypt a data key previously produced by ``wrap``."""


class LocalKeyStore(KeyStore):
    """AES-256-GCM master key held in an environment variable."""

    def __init__(self, master_key_b64: str, key_id: str) -> None:
        if not master_key_b64:
            raise KeyStoreError("MASTER_KEY_B64 is not set. Run: python scripts/gen_key.py")
        key = base64.b64decode(master_key_b64)
        if len(key) != 32:
            raise KeyStoreError("MASTER_KEY_B64 must decode to exactly 32 bytes")
        self._aead = AESGCM(key)
        self._key_id = key_id

    @property
    def key_id(self) -> str:
        return self._key_id

    def wrap(self, dek: bytes, context: str) -> bytes:
        nonce = os.urandom(12)
        return nonce + self._aead.encrypt(nonce, dek, context.encode())

    def unwrap(self, wrapped: bytes, context: str, key_id: str) -> bytes:
        if key_id != self._key_id:
            raise KeyStoreError(f"Unknown master key id {key_id!r}")
        return self._aead.decrypt(wrapped[:12], wrapped[12:], context.encode())


class AwsKmsKeyStore(KeyStore):
    """AWS KMS: the master key never leaves KMS."""

    def __init__(self, key_id: str, region: str) -> None:
        import boto3  # local import keeps boto3 optional for unit tests

        if not key_id:
            raise KeyStoreError("AWS_KMS_KEY_ID is not set")
        self._client = boto3.client("kms", region_name=region)
        self._key_id = key_id

    @property
    def key_id(self) -> str:
        return self._key_id

    def wrap(self, dek: bytes, context: str) -> bytes:
        resp = self._client.encrypt(KeyId=self._key_id, Plaintext=dek, EncryptionContext={"record": context})
        return resp["CiphertextBlob"]

    def unwrap(self, wrapped: bytes, context: str, key_id: str) -> bytes:
        resp = self._client.decrypt(CiphertextBlob=wrapped, KeyId=key_id, EncryptionContext={"record": context})
        return resp["Plaintext"]


@lru_cache
def get_key_store() -> KeyStore:
    s = get_settings()
    if s.key_store == "aws_kms":
        return AwsKmsKeyStore(s.aws_kms_key_id, s.aws_region)
    return LocalKeyStore(s.master_key_b64, s.master_key_id)
