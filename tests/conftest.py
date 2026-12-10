import pytest


@pytest.fixture(autouse=True)
def _never_call_live_api(monkeypatch):
    """Tests replay saved LLM responses; individual tests may override this."""
    monkeypatch.setenv("LLM_FIXTURES", "replay")
