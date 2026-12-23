"""Write the copilot's log as JSON Lines, with personal data hidden (L1 to L4)."""

import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

from copilot.config import API_KEY_SETTINGS
from copilot.safety import mask_pii

MAX_TEXT_CHARS = 500
MAX_BLOCKED_TEXT_CHARS = 200
KEY_LABEL = "[KEY]"


def _to_json_value(value: Any) -> Any:
    """Turn anything JSON does not know (like an error) into text, also inside dicts and lists."""
    if isinstance(value, dict):
        return {str(key): _to_json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_json_value(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def _api_keys() -> list[str]:
    """The API keys that are set in the environment right now."""
    keys = (os.environ.get(name, "").strip() for name in API_KEY_SETTINGS.values())
    return [key for key in keys if key]


def _hide_text(text: str, api_keys: list[str]) -> str:
    """Replace API keys with [KEY], then personal data with the R5 labels."""
    for key in api_keys:
        text = text.replace(key, KEY_LABEL)
    return mask_pii(text)


def _hide(value: Any, api_keys: list[str]) -> Any:
    """Hide keys and personal data in every text, also in dict keys, dicts and lists."""
    if isinstance(value, str):
        return _hide_text(value, api_keys)
    if isinstance(value, dict):
        return {_hide_text(key, api_keys): _hide(item, api_keys) for key, item in value.items()}
    if isinstance(value, list):
        return [_hide(item, api_keys) for item in value]
    return value


def _text_limit(event: str) -> int:
    return MAX_BLOCKED_TEXT_CHARS if event == "guardrail_blocked" else MAX_TEXT_CHARS


def _clean_fields(event: str, fields: dict[str, Any]) -> dict[str, Any]:
    """The 4 hiding steps, in this order: to JSON, keys, personal data, then the cut."""
    clean = _hide(_to_json_value(fields), _api_keys())
    if isinstance(clean.get("text"), str):
        clean["text"] = clean["text"][: _text_limit(event)]
    return clean


def log_event(path: str | Path, event: str, level: str = "INFO", **fields: Any) -> dict[str, Any]:
    """Write one JSON line to the log and return it as a dict.

    `thread_id` is left out when it is None. The folder is made if needed.
    """
    if fields.get("thread_id") is None:
        fields.pop("thread_id", None)
    line = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "level": level,
        "event": event,
        **_clean_fields(event, fields),
    }
    log_path = Path(path)
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as file:
        file.write(json.dumps(line) + "\n")
    return line
