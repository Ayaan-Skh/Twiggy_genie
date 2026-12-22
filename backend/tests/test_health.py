from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app


def test_health_returns_ok() -> None:
    client = TestClient(app)
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"ok": True}


def test_settings_defaults() -> None:
    s = Settings(_env_file=None)
    assert s.SIM_SPEED == 6
    assert s.ENFORCE_OPEN_HOURS is False
    assert "http://localhost:3000" in s.allowed_origins_list
