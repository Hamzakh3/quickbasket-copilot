"""Settings from the environment (or `.env`) and the chat model."""

import os
from datetime import date

from dotenv import load_dotenv
from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel
from langchain_core.rate_limiters import InMemoryRateLimiter

MAX_RETRIES = 3
DEFAULT_REQUESTS_PER_MINUTE = "6"
# The start of MODEL decides which key is used.
API_KEY_SETTINGS = {"google_genai": "GOOGLE_API_KEY", "groq": "GROQ_API_KEY"}


def _setting(name: str, default: str = "") -> str:
    """Read one setting. Variables that are already set win over `.env`."""
    load_dotenv()
    value = os.environ.get(name, "").strip() or default
    if not value:
        raise RuntimeError(f"{name} is missing. Copy .env.example to .env and fill in {name}.")
    return value


def _requests_per_minute() -> int:
    text = _setting("REQUESTS_PER_MINUTE", DEFAULT_REQUESTS_PER_MINUTE)
    if not text.isdecimal() or int(text) == 0:
        raise RuntimeError(f"REQUESTS_PER_MINUTE must be a whole number above 0, not {text!r}.")
    return int(text)


def get_model() -> BaseChatModel:
    """Make the chat model named in MODEL, with retries and a rate limiter."""
    model_name = _setting("MODEL")
    provider, _, name = model_name.partition(":")
    if provider not in API_KEY_SETTINGS or not name:
        raise RuntimeError(
            f"MODEL must look like google_genai:MODEL-NAME or groq:MODEL-NAME, not {model_name!r}."
        )
    # The temperature is left alone on purpose (S4).
    return init_chat_model(
        model_name,
        api_key=_setting(API_KEY_SETTINGS[provider]),
        max_retries=MAX_RETRIES,
        rate_limiter=InMemoryRateLimiter(requests_per_second=_requests_per_minute() / 60),
    )


def store_today() -> str:
    """Return the store's date as text, like "2026-12-21"."""
    text = _setting("STORE_TODAY")
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        raise RuntimeError(f"STORE_TODAY must look like 2026-12-21, not {text!r}.") from None


def main() -> None:
    """Make one real call to check the model name and the key."""
    try:
        model = get_model()
    except RuntimeError as error:
        raise SystemExit(str(error)) from None
    print(model.invoke("Say hello in one short sentence.").text)


if __name__ == "__main__":
    main()
