"""Exercise REST, chat SSE and the SDK Streamable HTTP client without a TCP listener."""

import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import httpx


@contextmanager
def local_service(official):
    from starlette.testclient import TestClient

    with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {
        "DATABASE_URL": "sqlite:///" + str(Path(temp) / "eval.db"),
        "DATA_DIR": "twiggy_genie_v1" if official else "data/demo",
        "APP_ENV": "local", "GEMINI_API_KEY": "", "EVAL_TOKEN_ENABLED": "true",
        "MCP_SERVER_URL": "http://127.0.0.1:8000/mcp",
        "PUBLIC_URL": "http://127.0.0.1:8000", "PORT": "8000",
    }):
        from app import agent
        from app.main import app
        from app.db import engine

        if engine.url.database != str(Path(temp) / "eval.db"):
            raise RuntimeError("Run in-process evaluation in a fresh Python process")
        try:
            with TestClient(app, base_url="http://127.0.0.1:8000") as h, patch.object(
                agent, "mcp_client", lambda **kw: httpx.AsyncClient(
                    transport=httpx.ASGITransport(app=app), **kw
                )
            ):
                yield h
        finally:
            engine.dispose()
