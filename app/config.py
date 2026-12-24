import os
import secrets
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")
env = os.getenv
PORT = int(env("PORT", "8000"))
PROD = env("APP_ENV") == "production"
PUBLIC = env("PUBLIC_URL", f"http://127.0.0.1:{PORT}").rstrip("/")
MCP_URL = env("MCP_SERVER_URL") or f"http://127.0.0.1:{PORT}/mcp"
ORIGINS = {PUBLIC, env("FRONTEND_URL", "http://localhost:5173").rstrip("/")}
if not PROD:
    ORIGINS |= {
        f"http://{h}:{p}"
        for h in ("127.0.0.1", "localhost")
        for p in (PORT, 5173, 6274)
    }
if urlparse(MCP_URL).scheme != "https" and urlparse(MCP_URL).hostname not in (
    "localhost",
    "127.0.0.1",
):
    raise RuntimeError("Use HTTPS for remote MCP servers")
SECRET = env("JWT_SECRET") or ("" if PROD else secrets.token_urlsafe(48))
if len(SECRET) < 32 or (PROD and not PUBLIC.startswith("https://")):
    raise RuntimeError(
        "Set a strong JWT_SECRET (32+ characters) and HTTPS PUBLIC_URL in production"
    )
TTL = int(env("CONFIRMATION_TTL_SECONDS", "300"))
SIM_SECONDS = int(env("SIMULATOR_SECONDS", "120"))
DATA = ROOT / env("DATA_DIR", "twiggy_genie_v1")
KEY = env("GEMINI_API_KEY", "")
MODEL = env("LLM_MODEL", "auto")
DB_URL = env("DATABASE_URL") or "sqlite:///./official.db"
if DB_URL.startswith(("postgres://", "postgresql://")):
    DB_URL = "postgresql+psycopg://" + DB_URL.split("://", 1)[1]
