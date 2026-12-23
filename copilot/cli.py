"""The staff terminal: the chat and logs commands (R27, R29, G8, L8).

    uv run python -m copilot.cli chat
    uv run python -m copilot.cli logs
    uv run python -m copilot.cli logs --last 20
"""

import argparse
import sys
import uuid
from pathlib import Path
from typing import Any

from langchain_core.messages import AIMessage

from copilot.agent import FIXED_REPLY, build_agent
from copilot.config import get_model
from copilot.logs import try_log_event
from copilot.store import Store

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DEFAULT_LOG_PATH = "logs/copilot.jsonl"
BANNER = 'QuickBasket copilot. Type "new" for a new chat, "exit" to stop.'


def _new_thread_id() -> str:
    return uuid.uuid4().hex


def _final_reply(messages: list[Any]) -> str:
    """The text of the last AI message: the whole reply, once (R27-b)."""
    last = next((m for m in reversed(messages) if isinstance(m, AIMessage)), None)
    return last.text if last is not None else ""


def _run_turn(agent: Any, thread_id: str, text: str) -> str:
    """Send one message, show each tool as it starts, and return the final reply."""
    config = {"configurable": {"thread_id": thread_id}}
    payload: Any = {"messages": [{"role": "user", "content": text}]}
    for chunk in agent.stream(payload, config, stream_mode="custom"):
        if isinstance(chunk, dict) and "tool" in chunk:
            print(f"  [tool] {chunk['tool']}")
    return _final_reply(agent.get_state(config).values["messages"])


def run_chat(agent: Any, log_path: str) -> None:
    """The chat loop. `new` starts a new chat, `exit`, Ctrl+C or Ctrl+D ends it (R27, Q12)."""
    print(BANNER)
    thread_id = _new_thread_id()
    while True:
        try:
            text = input("\nYou: ")
        except (EOFError, KeyboardInterrupt):
            print()
            return
        command = text.strip().lower()
        if command == "exit":
            return
        if command == "new":
            thread_id = _new_thread_id()
            print("New chat started.")
            continue
        try:
            reply = _run_turn(agent, thread_id, text)
        except (EOFError, KeyboardInterrupt):
            print()
            return
        except Exception as error:  # noqa: BLE001 - nothing may crash the chat (Q13)
            try_log_event(log_path, "error", level="ERROR", thread_id=thread_id, where="chat",
                          error=error)
            reply = FIXED_REPLY
        print(f"Copilot: {reply}")


def _chat(log_path: str) -> int:
    """Start the chat with the model from the settings. A missing setting stops it (R29)."""
    try:
        agent = build_agent(get_model(), Store(data_dir=DATA_DIR), log_path=log_path)
    except RuntimeError as error:
        try_log_event(log_path, "error", level="ERROR", where="chat", error=error)
        print(f"The chat cannot start: {error}", file=sys.stderr)
        return 1
    run_chat(agent, log_path)
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="copilot.cli", description="QuickBasket copilot")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("chat", help="chat with the copilot")
    return parser


def main(argv: list[str] | None = None, log_path: str = DEFAULT_LOG_PATH) -> int:
    """Read the command and run it. Returns the exit code."""
    args = _parser().parse_args(argv)
    if args.command == "chat":
        return _chat(log_path)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
