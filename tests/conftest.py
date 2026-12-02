import pytest

from agent import ai


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    """Tests never call OpenAI. Ranking falls back to word overlap when embed fails."""

    def no_model(*args, **kwargs):
        raise ai.AIUnavailable("no model calls in tests")

    monkeypatch.setattr(ai, "ask_json", no_model)
    monkeypatch.setattr(ai, "embed", no_model)
