"""Create a private local .env once. Preserve all user-supplied configuration."""

import os
import secrets
import shutil
from pathlib import Path

from dotenv import dotenv_values, set_key

root = Path(__file__).resolve().parents[1]
env = root / ".env"
if not env.exists():
    shutil.copy(root / ".env.example", env)
    env.chmod(0o600)
if not dotenv_values(env).get("JWT_SECRET") and not os.environ.get("JWT_SECRET"):
    set_key(str(env), "JWT_SECRET", secrets.token_urlsafe(48))
