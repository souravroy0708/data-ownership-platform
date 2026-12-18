"""Print a new random 256-bit master key (base64) for MASTER_KEY_B64."""

import base64
import secrets

print(base64.b64encode(secrets.token_bytes(32)).decode())
