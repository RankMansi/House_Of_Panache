import pytest

from agent import ai
from agent.tools import search
from agent.tools.shopify import CatalogError


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Every test gets its own empty data folder and never calls OpenAI or Shopify."""
    monkeypatch.setenv("PANACHE_DATA_DIR", str(tmp_path / "users"))

    def offline(*args, **kwargs):
        raise ai.AIUnavailable("no model calls in tests")

    monkeypatch.setattr(ai, "ask_json", offline)
    monkeypatch.setattr(ai, "embed", offline)

    def no_catalog(*args, **kwargs):
        raise CatalogError("no catalog calls in tests")

    monkeypatch.setattr(search, "shopify_search", no_catalog)
