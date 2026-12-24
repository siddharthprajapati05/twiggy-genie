import uvicorn

from .config import PORT, env

if __name__ == "__main__":
    uvicorn.run("app.main:app", host=env("HOST", "127.0.0.1"), port=PORT)
