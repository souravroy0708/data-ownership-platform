"""Acceptance criterion 5, checked by hand: what the database and file storage actually hold.

    docker compose exec api python -m scripts.inspect_at_rest "61,250" "Acme Software"
    (locally: cd backend && python -m scripts.inspect_at_rest "61,250")

Prints the raw stored bytes as an attacker with a database dump or the storage volume would see
them, searches every stored byte for the words you pass, then decrypts one record through the app
to show the data is intact for the people allowed to read it.
"""

from __future__ import annotations

import asyncio
import sys

from sqlalchemy import select, text

from app.db.session import dispose_engine, session_factory
from app.models.vault import Record, RecordFile
from app.services import vault as vault_svc
from app.services.storage import get_storage


def _hex(b: bytes, n: int = 24) -> str:
    return b[:n].hex(" ") + (" …" if len(b) > n else "")


async def main(words: list[str]) -> int:
    needles = [w.encode() for w in words] or [b"Acme", b"61,250"]
    storage = get_storage()
    found: list[str] = []
    async with session_factory()() as db:
        records = (await db.scalars(select(Record).order_by(Record.created_at.desc()).limit(5))).all()
        files = (await db.scalars(select(RecordFile).limit(5))).all()
        print("=== records table (latest 5), exactly as stored ===")
        for r in records:
            print(f"{r.id}  {r.category:12s}  key_id={r.key_id}")
            print(f"   wrapped_key ({len(r.wrapped_key)} B): {_hex(r.wrapped_key)}")
            print(f"   ciphertext  ({len(r.ciphertext)} B): {_hex(r.ciphertext)}")
        print("\n=== record_files (file names are encrypted too) ===")
        for f in files:
            blob = await storage.get(f.storage_key)
            print(f"{f.storage_key}\n   name ({len(f.name_ciphertext)} B): {_hex(f.name_ciphertext)}")
            print(f"   blob ({len(blob)} B): {_hex(blob)}")

        print(f"\n=== searching ALL stored bytes for: {', '.join(n.decode() for n in needles)} ===")
        dump = (await db.execute(text("SELECT string_agg(t::text, ' ') FROM records t"))).scalar() or ""
        rows = (await db.execute(text("SELECT ciphertext, wrapped_key FROM records"))).all()
        names = (await db.execute(text("SELECT name_ciphertext, storage_key FROM record_files"))).all()
        for needle in needles:
            hit = needle.decode() in dump or any(needle in bytes(c) or needle in bytes(k) for c, k in rows)
            hit = hit or any(needle in bytes(n) for n, _ in names)
            for _, key in names:
                hit = hit or needle in await storage.get(key)
            print(f"   {'FOUND  ✗' if hit else 'absent ✓'}  {needle.decode()!r}")
            if hit:
                found.append(needle.decode())

        if records:
            r = records[0]
            data = vault_svc.decrypt_record(r)
            print(f"\n=== the app can still read it (decrypted with the record's own key) ===\n{r.id}: {data}")
    await dispose_engine()
    print("\nRESULT:", "FAIL – plaintext found at rest" if found else "PASS – nothing readable at rest")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1:])))
