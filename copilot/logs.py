"""Write the copilot's log as JSON Lines, with personal data hidden (L1 to L4)."""

import json
import os
import sys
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


def _parse_line(line: str) -> dict[str, Any] | None:
    """Return one log line as a dict, or None when it is broken (Q8)."""
    try:
        event = json.loads(line)
    except json.JSONDecodeError:
        return None
    return event if isinstance(event, dict) else None


def read_events(path: str | Path) -> list[dict[str, Any]]:
    """Return every readable log line, oldest first. No file gives an empty list."""
    log_path = Path(path)
    if not log_path.exists():
        return []
    lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    return [event for event in map(_parse_line, lines) if event is not None]


def _is_refund_decision(event: dict[str, Any], decisions: tuple[str, ...]) -> bool:
    return (
        event.get("event") == "approval"
        and event.get("tool") == "issue_refund"
        and event.get("decision") in decisions
    )


def summarize_logs(path: str | Path) -> dict[str, int]:
    """Count the 8 things in L7 over the whole log. A missing file gives zeros."""
    events = read_events(path)

    def count(test: Any) -> int:
        return sum(1 for event in events if test(event))

    return {
        "messages_in": count(lambda e: e.get("event") == "message_in"),
        "messages_out": count(lambda e: e.get("event") == "message_out"),
        "tool_calls": count(lambda e: e.get("event") == "tool_call"),
        "tool_errors": count(lambda e: e.get("event") == "tool_call" and e.get("ok") is False),
        "blocked": count(
            lambda e: e.get("event") in ("guardrail_blocked", "prompt_leak_blocked")
        ),
        "refunds_approved": count(lambda e: _is_refund_decision(e, ("approve", "auto"))),
        "refunds_rejected": count(lambda e: _is_refund_decision(e, ("reject",))),
        "errors": count(lambda e: e.get("level") == "ERROR"),
    }


def try_log_event(
    path: str | Path, event: str, level: str = "INFO", **fields: Any
) -> dict[str, Any] | None:
    """Like `log_event`, but a log that cannot be written only gives a warning (Q7)."""
    try:
        return log_event(path, event, level=level, **fields)
    except (OSError, TypeError, ValueError) as error:
        print(f"Warning: the log could not be written ({type(error).__name__}).", file=sys.stderr)
        return None


_LINE_KEYS = ("time", "level", "event", "thread_id")
CHAT_ID_CHARS = 8


def _plain(value: Any) -> str:
    """One value as short text on one line."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return " ".join(value.split())
    return json.dumps(value, ensure_ascii=False)


def format_event(event: dict[str, Any]) -> str:
    """One log line in an easy-to-read form, not raw JSON (L8)."""
    parts = [str(event.get("time", "")).replace("T", " "), str(event.get("level", "")),
             str(event.get("event", ""))]
    if event.get("thread_id"):
        parts.append(f"chat {str(event['thread_id'])[:CHAT_ID_CHARS]}")
    nested = []
    for key, value in event.items():
        if key in _LINE_KEYS:
            continue
        if isinstance(value, dict):
            inner = ", ".join(f"{name}={_plain(item)}" for name, item in value.items())
            nested.append(f"{key}: {inner}")
        else:
            parts.append(f"{key}={_plain(value)}")
    return "  ".join(parts + nested)
