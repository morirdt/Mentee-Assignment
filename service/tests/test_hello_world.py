import importlib

import hello_world
import pytest
from fastapi.testclient import TestClient


@pytest.mark.parametrize("env, expected", [("1.2.3", "1.2.3"), (None, "0.0.0-dev")])
def test_reports_version(monkeypatch, env, expected):
    if env:
        monkeypatch.setenv("APP_VERSION", env)
    else:
        monkeypatch.delenv("APP_VERSION", raising=False)
    client = TestClient(importlib.reload(hello_world).app)

    response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {"message": "deliberately wrong", "version": expected}


def test_health():
    assert TestClient(hello_world.app).get("/health").status_code == 200
