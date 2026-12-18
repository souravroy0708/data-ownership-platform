"""Fill empty JWT_SECRET and MASTER_KEY_B64 in an env file. Never overwrites existing values."""
import base64
import re
import secrets
import sys
from pathlib import Path

path = Path(sys.argv[1] if len(sys.argv) > 1 else ".env")
text = path.read_text()
values = {
    "JWT_SECRET": secrets.token_urlsafe(48),
    "MASTER_KEY_B64": base64.b64encode(secrets.token_bytes(32)).decode(),
}
for key, value in values.items():
    if re.search(rf"^{key}=\S+", text, re.M):
        print(f"{key} already set, kept")
        continue
    text, n = re.subn(rf"^{key}=\s*$", f"{key}={value}", text, flags=re.M)
    if n == 0:
        text += f"\n{key}={value}\n"
    print(f"{key} generated")
path.write_text(text)
print(f"Updated {path}. Back up MASTER_KEY_B64: without it the vault cannot be decrypted.")
