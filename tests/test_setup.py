"""Setup tests (S3, S4, S6, S7). No network, no API key, no .env."""

import json
from pathlib import Path

import pytest
from langchain.agents import create_agent
from langchain_core.messages import ToolMessage
from langchain_core.tools import tool
from pydantic import BaseModel

from copilot.config import get_model, store_today
from tests.fakes import FakeChatModel, tool_call

DATA_DIR = Path(__file__).parent.parent / "data"


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """Made-up settings. Set variables always win over a local .env file."""
    monkeypatch.setenv("GOOGLE_API_KEY", "made-up-key")
    monkeypatch.setenv("MODEL", "google_genai:gemini-3.1-flash-lite")
    monkeypatch.setenv("STORE_TODAY", "2026-01-31")
    monkeypatch.setenv("REQUESTS_PER_MINUTE", "12")
    return monkeypatch


def test_S7_data_files_load() -> None:
    orders = json.loads((DATA_DIR / "orders.json").read_text(encoding="utf-8"))
    products = json.loads((DATA_DIR / "products.json").read_text(encoding="utf-8"))
    assert len(orders) == 25
    assert len(products) == 20


def test_S7_fake_model_calls_one_tool_in_an_agent() -> None:
    seen: list[str] = []

    @tool
    def echo(text: str) -> str:
        """Return the same text."""
        seen.append(text)
        return f"echo: {text}"

    model = FakeChatModel([tool_call("echo", {"text": "salaam"}), "All done."])
    agent = create_agent(model, tools=[echo])
    result = agent.invoke({"messages": [{"role": "user", "content": "Say salaam"}]})

    assert seen == ["salaam"]
    assert result["messages"][-1].content == "All done."
    assert [t.name for t in model.bound_tools] == ["echo"]
    assert len(model.calls) == 2
    assert model.calls[0][-1].content == "Say salaam"
    assert isinstance(model.calls[1][-1], ToolMessage)
    assert model.calls[1][-1].content == "echo: salaam"


def test_S6_fake_model_returns_structured_objects() -> None:
    class Answer(BaseModel):
        word: str

    model = FakeChatModel(structured=[Answer(word="yes")])
    assert model.with_structured_output(Answer).invoke("Is it?") == Answer(word="yes")
    assert model.calls[0][0].content == "Is it?"


def test_S7_settings_come_from_the_environment(settings: pytest.MonkeyPatch) -> None:
    model = get_model()
    assert store_today() == "2026-01-31"
    assert model.model.endswith("gemini-3.1-flash-lite")
    assert model.google_api_key.get_secret_value() == "made-up-key"
    assert model.rate_limiter.requests_per_second == pytest.approx(12 / 60)
    assert model.max_retries == 3


def test_S4_temperature_is_not_set(settings: pytest.MonkeyPatch) -> None:
    assert get_model().temperature is None  # None: Gemini uses its own default


@pytest.mark.parametrize("name", ["GOOGLE_API_KEY", "MODEL"])
def test_S4_missing_setting_stops_with_a_clear_message(
    settings: pytest.MonkeyPatch, name: str
) -> None:
    settings.setenv(name, "")  # empty, not deleted: a local .env cannot fill it in
    with pytest.raises(RuntimeError, match=name):
        get_model()


def test_S4_groq_model_uses_the_groq_key(settings: pytest.MonkeyPatch) -> None:
    settings.setenv("MODEL", "groq:made-up/model")
    settings.setenv("GROQ_API_KEY", "made-up-groq-key")
    settings.setenv("GOOGLE_API_KEY", "")  # not needed for Groq
    model = get_model()
    assert model.model_name == "made-up/model"
    assert model.groq_api_key.get_secret_value() == "made-up-groq-key"
    assert model.rate_limiter.requests_per_second == pytest.approx(12 / 60)
    assert model.max_retries == 3
    assert "temperature" not in model.model_fields_set


def test_S4_missing_groq_key_stops_with_a_clear_message(settings: pytest.MonkeyPatch) -> None:
    settings.setenv("MODEL", "groq:made-up/model")
    settings.setenv("GROQ_API_KEY", "")
    with pytest.raises(RuntimeError, match="GROQ_API_KEY"):
        get_model()


@pytest.mark.parametrize("value", ["made-up-model", "other:made-up-model", "groq:"])
def test_S4_bad_model_name_stops_with_a_clear_message(
    settings: pytest.MonkeyPatch, value: str
) -> None:
    settings.setenv("MODEL", value)
    with pytest.raises(RuntimeError, match="MODEL must"):
        get_model()


@pytest.mark.parametrize("value", ["0", "-1", "six"])
def test_S4_bad_rate_limit_stops_with_a_clear_message(
    settings: pytest.MonkeyPatch, value: str
) -> None:
    settings.setenv("REQUESTS_PER_MINUTE", value)
    with pytest.raises(RuntimeError, match="REQUESTS_PER_MINUTE"):
        get_model()


@pytest.mark.parametrize("value", ["", "21-12-2026"])
def test_S4_bad_store_date_stops_with_a_clear_message(
    settings: pytest.MonkeyPatch, value: str
) -> None:
    settings.setenv("STORE_TODAY", value)
    with pytest.raises(RuntimeError, match="STORE_TODAY"):
        store_today()


def test_S6_fake_model_can_fail() -> None:
    model = FakeChatModel([RuntimeError("model is down"), "Back again."])

    with pytest.raises(RuntimeError, match="model is down"):
        model.invoke("Where is QB-1005?")
    assert model.invoke("Where is QB-1005?").content == "Back again."
    assert len(model.calls) == 2
