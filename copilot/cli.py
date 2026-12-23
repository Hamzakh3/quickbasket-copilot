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
from langgraph.types import Command

from copilot.agent import FIXED_REPLY, build_agent
from copilot.config import get_model
from copilot.logs import format_event, read_events, summarize_logs, try_log_event
from copilot.store import Store

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DEFAULT_LOG_PATH = "logs/copilot.jsonl"
SUMMARY_LABELS = {
    "messages_in": "Messages in",
    "messages_out": "Messages out",
    "tool_calls": "Tool calls",
    "tool_errors": "Tool errors",
    "blocked": "Blocked messages",
    "refunds_approved": "Refunds approved",
    "refunds_rejected": "Refunds rejected",
    "errors": "Errors",
}
BANNER = 'QuickBasket copilot. Type "new" for a new chat, "exit" to stop.'


def _new_thread_id() -> str:
    return uuid.uuid4().hex


def _final_reply(messages: list[Any]) -> str:
    """The text of the last AI message: the whole reply, once (R27-b)."""
    last = next((m for m in reversed(messages) if isinstance(m, AIMessage)), None)
    return last.text if last is not None else ""


def _ask_reason() -> str:
    """A reject needs a reason. Empty or only spaces is asked again (G8-i)."""
    while True:
        reason = input("  Reason: ").strip()
        if reason:
            return reason
        print("  Please write a reason for the reject.")


def _ask_decision() -> dict[str, str]:
    """Only approve or reject count, also `new` and `exit` are asked again (Q6)."""
    while True:
        answer = input("  approve or reject? ").strip().lower()
        if answer == "approve":
            return {"type": "approve"}
        if answer == "reject":
            return {"type": "reject", "message": _ask_reason()}
        print("  Please type approve or reject.")


def _ask_decisions(request: dict[str, Any]) -> list[dict[str, str]]:
    """Ask staff about each waiting refund, one after the other, in order (G8)."""
    decisions = []
    for action in request["action_requests"]:
        print("Staff approval needed")
        print(f"  {action['description']}")
        decisions.append(_ask_decision())
    return decisions


def _run_turn(agent: Any, thread_id: str, text: str) -> str:
    """Send one message, show each tool as it starts, ask staff about refunds,
    and return the final reply."""
    config = {"configurable": {"thread_id": thread_id}}
    payload: Any = {"messages": [{"role": "user", "content": text}]}
    while True:
        for chunk in agent.stream(payload, config, stream_mode="custom"):
            if isinstance(chunk, dict) and "tool" in chunk:
                print(f"  [tool] {chunk['tool']}")
        state = agent.get_state(config)
        if not state.interrupts:
            return _final_reply(state.values["messages"])
        payload = Command(resume={"decisions": _ask_decisions(state.interrupts[0].value)})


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


def _show_summary(log_path: str) -> int:
    """Print the 8 counts with their names (L7, L8-a)."""
    for key, count in summarize_logs(log_path).items():
        print(f"{SUMMARY_LABELS[key] + ':':<19}{count}")
    return 0


def _show_last(log_path: str, last: int) -> int:
    """Print the last lines, oldest first, easy to read (L8)."""
    if last <= 0:
        print("--last must be a whole number above 0.", file=sys.stderr)
        return 2
    events = read_events(log_path)
    if not events:
        print("There are no log lines yet.")
        return 0
    for event in events[-last:]:
        print(format_event(event))
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="copilot.cli", description="QuickBasket copilot")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("chat", help="chat with the copilot")
    logs = commands.add_parser("logs", help="show the log summary or the last lines")
    logs.add_argument("--last", type=int, help="show the last N log lines instead")
    return parser


def main(argv: list[str] | None = None, log_path: str = DEFAULT_LOG_PATH) -> int:
    """Read the command and run it. Returns the exit code."""
    args = _parser().parse_args(argv)
    if args.command == "chat":
        return _chat(log_path)
    if args.last is None:
        return _show_summary(log_path)
    return _show_last(log_path, args.last)


if __name__ == "__main__":
    raise SystemExit(main())
