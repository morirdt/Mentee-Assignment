import os

from fastapi import FastAPI

VERSION = os.environ.get("APP_VERSION", "0.0.0-dev")
app = FastAPI(title="hello-world", version=VERSION)


@app.get("/")
async def hello():
    return {"message": "Hello, World!", "version": VERSION}


@app.get("/health")
async def health():
    return {"status": "ok"}
