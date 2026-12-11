"""Print the hash to put in PILOT_ALLOWLIST for a user id (for WhatsApp: the number without +, e.g. 4791234567).

Usage: USER_HASH_SALT=... python scripts/hash_user.py whatsapp 4791234567
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.db.models import hash_channel_user  # noqa: E402

if len(sys.argv) != 3:
    raise SystemExit(__doc__)
print(hash_channel_user(sys.argv[1], sys.argv[2]))
