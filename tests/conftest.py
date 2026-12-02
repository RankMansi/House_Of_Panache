import pytest

from agent import ai


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Every test gets its own empty data folder and never calls OpenAI."""
    monkeypatch.setenv("PANACHE_DATA_DIR", str(tmp_path / "users"))

    def offline(*args, **kwargs):
        raise ai.AIUnavailable("no model calls in tests")

    monkeypatch.setattr(ai, "ask_json", offline)
    monkeypatch.setattr(ai, "embed", offline)
