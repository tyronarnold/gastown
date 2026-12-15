import pytest


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    """Keep every test off the real db/finally.db and on the simulator.

    ``app.main`` loads the project ``.env`` on import, which may set a Massive
    key; tests must never poll the real API.
    """
    monkeypatch.setenv("DB_PATH", str(tmp_path / "finally.db"))
    monkeypatch.delenv("MASSIVE_API_KEY", raising=False)
