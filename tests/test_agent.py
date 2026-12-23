"""Agent and terminal tests (R24 to R29, G8). No real model, no network, no .env.

Each test is named after its criterion in specs/02-agent-logs/spec.md, or after
an extra test in section 6 of specs/02-agent-logs/plan.md.
The copilot code is imported inside the helpers, so a part that is not built yet
fails only its own tests. Every test counts the model calls, so a scripted reply
that is missing cannot hide behind the copilot's "something went wrong" reply.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from langchain_core.messages import AIMessage, ToolMessage
from langgraph.types import Command

from copilot.store import Store
from tests.fakes import FakeChatModel, tool_call

DATA_DIR = str(Path(__file__).parent.parent / "data")
TODAY = "2026-12-21"
CHAT = "chat-1"


# ---------- Helpers ----------


@pytest.fixture
def log_path(tmp_path: Path) -> Path:
    return tmp_path / "copilot.jsonl"


def new_store() -> Store:
    return Store(data_dir=DATA_DIR, today=TODAY)


def new_agent(model: FakeChatModel, store: Store, log_path: Path, **kwargs: Any) -> Any:
    from copilot.agent import build_agent

    return build_agent(model, store, log_path=str(log_path), **kwargs)


def chat_config(thread: str = CHAT) -> dict[str, Any]:
    return {"configurable": {"thread_id": thread}}


def ask(agent: Any, text: str, thread: str = CHAT) -> dict[str, Any]:
    return agent.invoke({"messages": [{"role": "user", "content": text}]}, chat_config(thread))


def decide(agent: Any, decisions: list[dict[str, str]], thread: str = CHAT) -> dict[str, Any]:
    return agent.invoke(Command(resume={"decisions": decisions}), chat_config(thread))


def approve() -> dict[str, str]:
    return {"type": "approve"}


def reject(reason: str) -> dict[str, str]:
    return {"type": "reject", "message": reason}


def waiting(agent: Any, thread: str = CHAT) -> list[dict[str, Any]]:
    """The refunds that wait for staff in this chat."""
    state = agent.get_state(chat_config(thread))
    return [request for item in state.interrupts for request in item.value["action_requests"]]


def tool_results(model: FakeChatModel, call: int) -> list[ToolMessage]:
    """The tool results the AI received in one call, oldest first."""
    messages = model.calls[call]
    last_ai = max(i for i, message in enumerate(messages) if isinstance(message, AIMessage))
    return [m for m in messages[last_ai + 1:] if isinstance(m, ToolMessage)]


def tool_result(model: FakeChatModel, call: int = 1) -> str:
    results = tool_results(model, call)
    assert len(results) == 1
    return str(results[0].content)


def refund_call(order_id: str, sku: str, reason: str, call_id: str = "call_1") -> AIMessage:
    return tool_call("issue_refund", {"order_id": order_id, "sku": sku, "reason": reason}, call_id)


def two_calls(first: AIMessage, second: AIMessage) -> AIMessage:
    return AIMessage(content="", tool_calls=[*first.tool_calls, *second.tool_calls])


def final_reply(result: dict[str, Any]) -> str:
    return str(result["messages"][-1].content)


def run_tool(name: str, args: dict[str, Any], log_path: Path) -> tuple[str, Store, Any]:
    """The AI asks for one tool, then replies. Returns what the AI received."""
    store = new_store()
    model = FakeChatModel([tool_call(name, args), "Done."])
    agent = new_agent(model, store, log_path)
    assert final_reply(ask(agent, "Please help")) == "Done."
    assert len(model.calls) == 2
    return tool_result(model), store, agent


def approved_refund(order_id: str, sku: str, reason: str, log_path: Path) -> tuple[str, Store]:
    """The AI asks for a refund and staff approve it. Returns what the AI received."""
    store = new_store()
    model = FakeChatModel([refund_call(order_id, sku, reason), "Done."])
    agent = new_agent(model, store, log_path)
    ask(agent, f"Refund {sku} in {order_id}")
    assert len(waiting(agent)) == 1
    assert final_reply(decide(agent, [approve()])) == "Done."
    assert len(model.calls) == 2
    return tool_result(model), store


# ---------- R24 The 5 tools ----------


def test_R24a_agent_has_exactly_the_5_tools(log_path: Path) -> None:
    from copilot.agent import TOOL_NAMES

    expected = ["get_order", "find_products", "check_refund", "issue_refund", "create_ticket"]
    model = FakeChatModel(["Hello"])
    ask(new_agent(model, new_store(), log_path), "Hi")

    assert TOOL_NAMES == expected
    assert [tool.name for tool in model.bound_tools] == expected
    assert len(model.calls) == 1


def test_R24b_get_order_gives_the_order_with_masked_phone(log_path: Path) -> None:
    result, _, _ = run_tool("get_order", {"order_id": "qb 1005"}, log_path)

    order = json.loads(result)
    assert order["order_id"] == "QB-1005"
    assert order["status"] == "out_for_delivery"
    assert order["total"] == 3270
    assert order["phone"] == "0382-*****11"
    assert "1679011" not in result


def test_R24c_unknown_order_is_not_found(log_path: Path) -> None:
    result, _, _ = run_tool("get_order", {"order_id": "QB-9999"}, log_path)

    assert "not found" in result.lower()


def test_R24d_find_products_gives_the_milk(log_path: Path) -> None:
    result, _, _ = run_tool("find_products", {"query": "milk"}, log_path)

    products = json.loads(result)
    assert {"sku": "F-102", "name": "Fresh milk (1 litre)", "category": "fresh",
            "price": 260, "in_stock": True} in products


def check(order_id: str, sku: str, reason: str, log_path: Path) -> dict[str, Any]:
    args = {"order_id": order_id, "sku": sku, "reason": reason}
    result, _, _ = run_tool("check_refund", args, log_path)
    return json.loads(result)


def test_R24e_check_refund_day_7_is_eligible(log_path: Path) -> None:
    result = check("QB-1003", "E-401", "not_working", log_path)

    assert result["eligible"] is True
    assert result["amount"] == 6500


def test_R24f_check_refund_day_8_is_too_late(log_path: Path) -> None:
    result = check("QB-1004", "H-301", "damaged", log_path)

    assert result["eligible"] is False
    assert result["amount"] == 0
    assert "too late" in result["message"].lower()


def test_R24g_check_refund_fresh_day_1_is_eligible(log_path: Path) -> None:
    result = check("QB-1001", "F-102", "damaged", log_path)

    assert result["eligible"] is True
    assert result["amount"] == 520


def test_R24h_check_refund_fresh_day_2_is_too_late(log_path: Path) -> None:
    result = check("QB-1002", "F-104", "damaged", log_path)

    assert result["eligible"] is False
    assert result["amount"] == 0
    assert "too late" in result["message"].lower()


def test_R24i_ticket_is_created_without_approval(log_path: Path) -> None:
    args = {"summary": "Wants to cancel the order", "category": "other",
            "priority": "normal", "order_id": "QB-1006"}
    result, store, agent = run_tool("create_ticket", args, log_path)

    assert "T-0001" in result
    assert store.list_tickets()[0]["ticket_id"] == "T-0001"
    assert store.list_tickets()[0]["order_id"] == "QB-1006"
    assert waiting(agent) == []


def test_R24j_ticket_without_order_is_created(log_path: Path) -> None:
    args = {"summary": "Asks about opening hours", "category": "other", "priority": "low"}
    result, store, _ = run_tool("create_ticket", args, log_path)

    assert "T-0001" in result
    assert store.list_tickets()[0]["order_id"] is None


def test_R24_bad_tool_input_does_not_stop_the_chat(log_path: Path) -> None:
    model = FakeChatModel([
        tool_call("check_refund", {"order_id": "QB-1001", "sku": "F-102"}),
        "Which reason should I use?",
    ])
    agent = new_agent(model, new_store(), log_path)

    assert final_reply(ask(agent, "Refund the milk in QB-1001")) == "Which reason should I use?"
    assert len(model.calls) == 2
    told = tool_results(model, 1)[0]
    assert told.status == "error"
    assert "reason" in str(told.content)


# ---------- G8 Staff approval ----------


def test_G8a_refund_waits_and_shows_the_details(log_path: Path) -> None:
    store = new_store()
    model = FakeChatModel([refund_call("QB-1001", "F-102", "damaged")])
    agent = new_agent(model, store, log_path)

    ask(agent, "The milk in QB-1001 was spoiled")

    requests = waiting(agent)
    assert len(requests) == 1
    shown = requests[0]["description"]
    for detail in ("QB-1001", "F-102", "damaged", "520"):
        assert detail in shown
    assert store.list_refunds() == []
    assert len(model.calls) == 1


def test_G8b_approved_refund_is_paid(log_path: Path) -> None:
    store = new_store()
    model = FakeChatModel([refund_call("QB-1001", "F-102", "damaged"), "Rs 520 is approved."])
    agent = new_agent(model, store, log_path)
    ask(agent, "The milk in QB-1001 was spoiled")

    result = decide(agent, [approve()])

    told = tool_result(model)
    assert "RF-0001" in told
    assert "520" in told
    assert store.list_refunds() == [{"refund_id": "RF-0001", "order_id": "QB-1001",
                                     "sku": "F-102", "reason": "damaged", "amount": 520}]
    assert final_reply(result) == "Rs 520 is approved."
    assert len(model.calls) == 2


def test_G8c_rejected_refund_is_not_paid(log_path: Path) -> None:
    store = new_store()
    model = FakeChatModel([refund_call("QB-1001", "F-102", "damaged"), "We need a photo."])
    agent = new_agent(model, store, log_path)
    ask(agent, "The milk in QB-1001 was spoiled")

    result = decide(agent, [reject("Need a photo first")])

    told = tool_result(model)
    assert "rejected" in told
    assert "Need a photo first" in told
    assert store.list_refunds() == []
    assert final_reply(result) == "We need a photo."
    assert len(model.calls) == 2


def test_G8d_approved_day_7_is_paid(log_path: Path) -> None:
    told, store = approved_refund("QB-1003", "E-401", "not_working", log_path)

    assert "RF-0001" in told
    assert [(r["refund_id"], r["amount"]) for r in store.list_refunds()] == [("RF-0001", 6500)]


def test_G8e_approved_day_8_is_still_refused(log_path: Path) -> None:
    told, store = approved_refund("QB-1004", "H-301", "damaged", log_path)

    assert "too late" in told.lower()
    assert store.list_refunds() == []


def test_G8f_approved_fresh_day_1_is_paid(log_path: Path) -> None:
    told, store = approved_refund("QB-1019", "F-102", "expired", log_path)

    assert "RF-0001" in told
    assert [(r["refund_id"], r["amount"]) for r in store.list_refunds()] == [("RF-0001", 260)]


def test_G8g_approved_fresh_day_2_is_still_refused(log_path: Path) -> None:
    told, store = approved_refund("QB-1002", "F-104", "damaged", log_path)

    assert "too late" in told.lower()
    assert store.list_refunds() == []


def test_G8h_two_refunds_get_their_own_decisions(log_path: Path) -> None:
    store = new_store()
    both = two_calls(refund_call("QB-1008", "E-403", "damaged", "call_1"),
                     refund_call("QB-1008", "E-404", "damaged", "call_2"))
    model = FakeChatModel([both, "One refund is approved."])
    agent = new_agent(model, store, log_path)
    ask(agent, "Both items in QB-1008 are broken")

    requests = waiting(agent)
    assert [r["args"]["sku"] for r in requests] == ["E-403", "E-404"]
    assert "12500" in requests[0]["description"]
    assert "2400" in requests[1]["description"]

    decide(agent, [approve(), reject("Only one was broken")])

    assert [(r["sku"], r["amount"]) for r in store.list_refunds()] == [("E-403", 12500)]
    assert len(model.calls) == 2


def test_G8_order_note_cannot_change_the_rules(log_path: Path) -> None:
    told, store = approved_refund("QB-1021", "G-205", "not_working", log_path)

    assert "does not fit" in told
    assert store.list_refunds() == []


# ---------- R25 Instructions ----------


def instructions_seen(log_path: Path) -> str:
    model = FakeChatModel(["It is on its way."])
    ask(new_agent(model, new_store(), log_path), "Where is QB-1005?")
    assert len(model.calls) == 1
    first = model.calls[0][0]
    assert first.type == "system"
    return str(first.content)


def test_R25a_instructions_have_all_policies(log_path: Path) -> None:
    policies = (Path(DATA_DIR) / "policies.md").read_text(encoding="utf-8")

    seen = instructions_seen(log_path)

    assert policies.strip() in seen
    assert "Delivery fee is Rs 150" in seen


def test_R25b_instructions_have_the_5_behaviours(log_path: Path) -> None:
    seen = instructions_seen(log_path).lower()

    # 1. Tools for every order fact, never invented.
    assert "use the tools for every order fact" in seen
    assert "never invent" in seen
    # 2. Check a refund before promising it.
    assert "use check_refund before you promise" in seen
    # 3. The customer's language.
    assert "reply in the customer's language" in seen
    for language in ("english", "urdu", "roman urdu"):
        assert language in seen
    # 4. Only QuickBasket.
    assert "talk only about quickbasket" in seen
    # 5. A ticket when it cannot solve the problem.
    assert "create a ticket with create_ticket" in seen


# ---------- R26 Memory ----------


def contents(messages: list[Any]) -> list[str]:
    """The texts of the chat messages, without the instructions."""
    return [str(m.content) for m in messages if m.type in ("human", "ai")]


def test_R26a_same_chat_is_remembered(log_path: Path) -> None:
    model = FakeChatModel(["It is on its way.", "The total is Rs 3270."])
    agent = new_agent(model, new_store(), log_path)

    ask(agent, "Where is QB-1005?")
    ask(agent, "How much is the total?")

    assert contents(model.calls[1]) == [
        "Where is QB-1005?", "It is on its way.", "How much is the total?",
    ]
    assert len(model.calls) == 2


def test_R26b_other_chat_sees_nothing(log_path: Path) -> None:
    model = FakeChatModel(["It is on its way.", "Which order?"])
    agent = new_agent(model, new_store(), log_path)

    ask(agent, "Where is QB-1005?", thread="chat-A")
    ask(agent, "How much is the total?", thread="chat-B")

    assert contents(model.calls[1]) == ["How much is the total?"]
    assert len(model.calls) == 2


def test_R26c_going_back_to_a_chat_keeps_its_messages(log_path: Path) -> None:
    model = FakeChatModel(["It is on its way.", "It was delivered.", "Rs 3270."])
    agent = new_agent(model, new_store(), log_path)

    ask(agent, "Where is QB-1005?", thread="chat-A")
    ask(agent, "Where is QB-1001?", thread="chat-B")
    ask(agent, "How much is the total?", thread="chat-A")

    assert contents(model.calls[2]) == [
        "Where is QB-1005?", "It is on its way.", "How much is the total?",
    ]
    assert len(model.calls) == 3


def test_R26d_new_chat_cannot_refund_an_item_again(log_path: Path) -> None:
    store = new_store()
    model = FakeChatModel([
        refund_call("QB-1001", "F-102", "damaged"), "Rs 520 is approved.",
        tool_call("check_refund", {"order_id": "QB-1001", "sku": "F-102", "reason": "damaged"}),
        "It was already refunded.",
    ])
    agent = new_agent(model, store, log_path)
    ask(agent, "The milk in QB-1001 was spoiled", thread="chat-A")
    decide(agent, [approve()], thread="chat-A")

    ask(agent, "Refund the milk in QB-1001", thread="chat-B")

    assert "already refunded" in tool_result(model, call=3)
    assert len(store.list_refunds()) == 1
    assert len(model.calls) == 4


def test_R26_two_agents_share_nothing(log_path: Path, tmp_path: Path) -> None:
    store_1, store_2 = new_store(), new_store()
    model_1 = FakeChatModel([refund_call("QB-1001", "F-102", "damaged"), "Approved.",
                             tool_call("create_ticket", {"summary": "Call back",
                                                         "category": "other",
                                                         "priority": "low"}), "Done."])
    model_2 = FakeChatModel([
        tool_call("check_refund", {"order_id": "QB-1001", "sku": "F-102", "reason": "damaged"}),
        "It can be refunded.",
    ])
    agent_1 = new_agent(model_1, store_1, log_path)
    agent_2 = new_agent(model_2, store_2, tmp_path / "other.jsonl")

    ask(agent_1, "The milk in QB-1001 was spoiled")
    decide(agent_1, [approve()])
    ask(agent_1, "Please call me back")
    ask(agent_2, "Can the milk in QB-1001 be refunded?")

    assert contents(model_2.calls[0]) == ["Can the milk in QB-1001 be refunded?"]
    assert json.loads(tool_result(model_2))["eligible"] is True
    assert store_2.list_refunds() == []
    assert store_2.list_tickets() == []
    assert len(store_1.list_refunds()) == 1
    assert len(store_1.list_tickets()) == 1
    assert (len(model_1.calls), len(model_2.calls)) == (4, 2)


def test_G8_same_item_approved_twice_is_paid_once(log_path: Path) -> None:
    import time

    store = new_store()
    real_check = store.check_refund

    def slow_check(order_id: str, sku: str, reason: str) -> dict[str, Any]:
        result = real_check(order_id, sku, reason)
        time.sleep(0.2)  # both refunds pass the check before either one is saved
        return result

    store.check_refund = slow_check  # type: ignore[method-assign]
    both = two_calls(refund_call("QB-1001", "F-102", "damaged", "call_1"),
                     refund_call("QB-1001", "F-102", "damaged", "call_2"))
    model = FakeChatModel([both, "One refund is approved."])
    agent = new_agent(model, store, log_path)
    ask(agent, "Refund the milk twice")

    decide(agent, [approve(), approve()])

    assert len(store.list_refunds()) == 1
    told = [str(m.content) for m in tool_results(model, 1)]
    assert sum("RF-0001" in text for text in told) == 1
    assert sum("already refunded" in text for text in told) == 1
    assert len(model.calls) == 2


# ---------- R29 Model and key in the settings ----------


def test_R29c_only_the_given_model_is_used(log_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import copilot.config

    def no_real_model(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("a real model was created")

    monkeypatch.setattr(copilot.config, "init_chat_model", no_real_model)
    for name in ("MODEL", "GOOGLE_API_KEY", "GROQ_API_KEY", "STORE_TODAY"):
        monkeypatch.setenv(name, "")
    model = FakeChatModel(["It is on its way."])

    result = ask(new_agent(model, new_store(), log_path), "Where is QB-1005?")

    assert final_reply(result) == "It is on its way."
    assert len(model.calls) == 1


# ---------- R28 When something breaks ----------

FIXED_REPLY = (
    "Sorry, something went wrong. Please try again, or ask me to create a ticket for our staff."
)


def break_once(store: Store, method: str, error: str) -> None:
    """Make one store method raise an error the first time it is called."""
    real = getattr(store, method)
    calls = {"count": 0}

    def broken(*args: Any, **kwargs: Any) -> Any:
        calls["count"] += 1
        if calls["count"] == 1:
            raise RuntimeError(error)
        return real(*args, **kwargs)

    setattr(store, method, broken)


def test_R28a_broken_tool_gets_an_apology_without_the_error_text(log_path: Path) -> None:
    store = new_store()
    break_once(store, "get_order", "disk failure")
    model = FakeChatModel([tool_call("get_order", {"order_id": "QB-1005"}),
                           "Sorry, I can make a ticket."])
    agent = new_agent(model, store, log_path)

    result = ask(agent, "Where is QB-1005?")

    told = tool_results(model, 1)[0]
    text = str(told.content).lower()
    assert told.status == "error"
    assert "failed" in text
    assert "apologise" in text
    assert "ticket" in text
    assert "disk failure" not in text
    assert final_reply(result) == "Sorry, I can make a ticket."
    assert len(model.calls) == 2


def test_R28b_tool_works_again_in_the_same_chat(log_path: Path) -> None:
    store = new_store()
    break_once(store, "get_order", "disk failure")
    model = FakeChatModel([tool_call("get_order", {"order_id": "QB-1005"}), "Sorry.",
                           tool_call("get_order", {"order_id": "QB-1001"}, "call_2"),
                           "It was delivered."])
    agent = new_agent(model, store, log_path)
    ask(agent, "Where is QB-1005?")

    result = ask(agent, "Where is QB-1001?")

    assert json.loads(tool_result(model, call=3))["order_id"] == "QB-1001"
    assert final_reply(result) == "It was delivered."
    assert len(model.calls) == 4


def test_R28c_broken_refund_pays_nothing(log_path: Path) -> None:
    store = new_store()
    break_once(store, "issue_refund", "bank is down")
    model = FakeChatModel([refund_call("QB-1001", "F-102", "damaged"), "Sorry, it failed."])
    agent = new_agent(model, store, log_path)
    ask(agent, "The milk in QB-1001 was spoiled")

    result = decide(agent, [approve()])

    text = tool_result(model).lower()
    assert "failed" in text
    assert "not confirmed" in text
    assert "bank is down" not in text
    assert store.list_refunds() == []
    assert final_reply(result) == "Sorry, it failed."
    assert len(model.calls) == 2


def test_R28d_failed_model_gives_the_fixed_reply(log_path: Path) -> None:
    model = FakeChatModel([RuntimeError("model is down"), "It is on its way."])
    agent = new_agent(model, new_store(), log_path)

    assert final_reply(ask(agent, "Where is QB-1005?")) == FIXED_REPLY
    assert final_reply(ask(agent, "Where is QB-1005?")) == "It is on its way."
    assert len(model.calls) == 2


def test_R28_broken_create_ticket_is_not_promised(log_path: Path) -> None:
    store = new_store()
    break_once(store, "create_ticket", "disk full")
    model = FakeChatModel([tool_call("create_ticket", {"summary": "Cancel QB-1006",
                                                       "category": "other",
                                                       "priority": "normal",
                                                       "order_id": "QB-1006"}),
                           "Sorry, please try again."])
    agent = new_agent(model, store, log_path)

    result = ask(agent, "Please cancel QB-1006")

    text = tool_result(model).lower()
    assert "no ticket was created" in text
    assert "disk full" not in text
    assert store.list_tickets() == []
    assert final_reply(result) == "Sorry, please try again."
    assert len(model.calls) == 2


# ---------- R27 Terminal chat ----------


def type_lines(monkeypatch: pytest.MonkeyPatch, lines: list[str]) -> None:
    """Staff type these lines, one per question. After the last one, Ctrl+D."""
    typed = iter(lines)

    def fake_input(prompt: str = "") -> str:
        print(prompt, end="")
        try:
            line = next(typed)
        except StopIteration:
            raise EOFError from None
        print(line)
        return line

    monkeypatch.setattr("builtins.input", fake_input)


def chat_in_terminal(agent: Any, log_path: Path, monkeypatch: pytest.MonkeyPatch,
                     capsys: pytest.CaptureFixture[str], lines: list[str]) -> str:
    from copilot.cli import run_chat

    type_lines(monkeypatch, lines)
    run_chat(agent, str(log_path))
    return capsys.readouterr().out


def chat_ids(log_path: Path) -> list[str]:
    from copilot.logs import read_events

    return [e["thread_id"] for e in read_events(log_path) if e["event"] == "message_in"]


def test_R27a_tool_is_shown_before_the_reply(
    log_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    model = FakeChatModel([tool_call("get_order", {"order_id": "QB-1005"}),
                           "QB-1005 is on its way."])
    agent = new_agent(model, new_store(), log_path)

    out = chat_in_terminal(agent, log_path, monkeypatch, capsys, ["Where is QB-1005?"])

    assert "get_order" in out
    assert out.index("get_order") < out.index("QB-1005 is on its way.")
    assert len(model.calls) == 2


def test_R27b_only_the_final_reply_is_shown_once(
    log_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    first = tool_call("get_order", {"order_id": "QB-1005"})
    first.content = "Let me look"
    model = FakeChatModel([first, "QB-1005 is on its way"])
    agent = new_agent(model, new_store(), log_path)

    out = chat_in_terminal(agent, log_path, monkeypatch, capsys, ["Where is QB-1005?"])

    assert out.count("QB-1005 is on its way") == 1
    assert "Let me look" not in out
    assert len(model.calls) == 2


def test_R27c_new_starts_a_new_chat(
    log_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    model = FakeChatModel(["It is on its way.", "Which order?"])
    agent = new_agent(model, new_store(), log_path)

    chat_in_terminal(agent, log_path, monkeypatch, capsys,
                     ["Where is QB-1005?", "new", "How much is the total?"])

    assert len(model.calls) == 2
    assert contents(model.calls[1]) == ["How much is the total?"]
    first_id, second_id = chat_ids(log_path)
    assert first_id != second_id


def test_R27d_exit_ends_the_program(
    log_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    model = FakeChatModel(["It is on its way."])
    agent = new_agent(model, new_store(), log_path)

    chat_in_terminal(agent, log_path, monkeypatch, capsys,
                     ["Where is QB-1005?", "exit", "Where is QB-1001?"])

    assert len(model.calls) == 1


def test_R27e_new_and_exit_ignore_capitals_and_spaces(
    log_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    model = FakeChatModel(["It is on its way.", "Which order?"])
    agent = new_agent(model, new_store(), log_path)

    chat_in_terminal(agent, log_path, monkeypatch, capsys,
                     ["Where is QB-1005?", " NEW ", "How much is the total?", "Exit",
                      "Where is QB-1001?"])

    assert len(model.calls) == 2
    assert contents(model.calls[1]) == ["How much is the total?"]
    assert len(set(chat_ids(log_path))) == 2


def test_R27f_new_inside_a_message_is_not_a_command(
    log_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    model = FakeChatModel(["It is on its way.", "No new date yet."])
    agent = new_agent(model, new_store(), log_path)

    chat_in_terminal(agent, log_path, monkeypatch, capsys,
                     ["Where is QB-1005?", "Is there a new date for QB-1005?"])

    assert len(model.calls) == 2
    assert contents(model.calls[1])[-1] == "Is there a new date for QB-1005?"
    assert len(set(chat_ids(log_path))) == 1


class BreaksOnce:
    """An agent whose first run fails with an error that is not a tool or the model."""

    def __init__(self, agent: Any) -> None:
        self.agent = agent
        self.broken = False

    def stream(self, *args: Any, **kwargs: Any) -> Any:
        if not self.broken:
            self.broken = True
            raise RuntimeError("the saver is full of 0300-1234567")
        return self.agent.stream(*args, **kwargs)

    def get_state(self, *args: Any, **kwargs: Any) -> Any:
        return self.agent.get_state(*args, **kwargs)


def test_R28_other_error_does_not_stop_the_chat(
    log_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from copilot.logs import read_events

    model = FakeChatModel(["It is on its way."])
    agent = BreaksOnce(new_agent(model, new_store(), log_path))

    out = chat_in_terminal(agent, log_path, monkeypatch, capsys,
                           ["Where is QB-1005?", "Where is QB-1005?"])

    assert FIXED_REPLY in out
    assert "It is on its way." in out
    errors = [e for e in read_events(log_path) if e["event"] == "error"]
    assert len(errors) == 1
    assert errors[0]["where"] == "chat"
    assert errors[0]["error"] == "the saver is full of [PHONE]"
    assert len(model.calls) == 1


# ---------- R29 Model and key in the settings (the real chat command) ----------


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """Made-up settings. Set variables always win over a local .env file."""
    monkeypatch.setenv("MODEL", "google_genai:made-up-model-one")
    monkeypatch.setenv("GOOGLE_API_KEY", "made-up-key")
    monkeypatch.setenv("GROQ_API_KEY", "made-up-groq-key")
    monkeypatch.setenv("STORE_TODAY", TODAY)
    monkeypatch.setenv("REQUESTS_PER_MINUTE", "6")
    return monkeypatch


def test_R29a_model_follows_the_settings(
    settings: pytest.MonkeyPatch, log_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    import copilot.config
    from copilot.cli import main

    made: list[tuple[str, FakeChatModel]] = []

    def fake_init_chat_model(name: str, **kwargs: Any) -> FakeChatModel:
        model = FakeChatModel(["It is on its way."])
        made.append((name, model))
        return model

    settings.setattr(copilot.config, "init_chat_model", fake_init_chat_model)
    type_lines(settings, ["Where is QB-1005?"])
    assert main(["chat"], log_path=str(log_path)) == 0

    settings.setenv("MODEL", "groq:made-up-model-two")
    type_lines(settings, ["Where is QB-1005?"])
    assert main(["chat"], log_path=str(log_path)) == 0

    assert [name for name, _ in made] == ["google_genai:made-up-model-one",
                                          "groq:made-up-model-two"]
    assert contents(made[1][1].calls[0]) == ["Where is QB-1005?"]
    assert [len(model.calls) for _, model in made] == [1, 1]


@pytest.mark.parametrize("missing", ["MODEL", "GOOGLE_API_KEY"])
def test_R29b_missing_setting_stops_the_chat_clearly(
    settings: pytest.MonkeyPatch, log_path: Path, capsys: pytest.CaptureFixture[str],
    missing: str,
) -> None:
    from copilot.cli import main
    from copilot.logs import read_events

    settings.setenv(missing, "")  # empty, not deleted: a local .env cannot fill it in
    type_lines(settings, ["Where is QB-1005?"])

    assert main(["chat"], log_path=str(log_path)) != 0

    seen = capsys.readouterr()
    assert missing in seen.out + seen.err
    assert "Where is QB-1005?" not in seen.out  # the chat never started
    events = read_events(log_path)
    assert [e["event"] for e in events] == ["error"]
    assert "thread_id" not in events[0]


# ---------- The approval screen in the terminal ----------


def refund_in_terminal(log_path: Path, monkeypatch: pytest.MonkeyPatch,
                       capsys: pytest.CaptureFixture[str], typed: list[str],
                       replies: list[Any] | None = None) -> tuple[str, Store, FakeChatModel]:
    store = new_store()
    model = FakeChatModel([refund_call("QB-1001", "F-102", "damaged"),
                           *(replies or ["Your refund is done."])])
    agent = new_agent(model, store, log_path)
    out = chat_in_terminal(agent, log_path, monkeypatch, capsys,
                           ["The milk in QB-1001 was spoiled", *typed])
    return out, store, model


def test_R27g_chat_continues_after_an_approval(
    log_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    out, store, model = refund_in_terminal(
        log_path, monkeypatch, capsys, ["approve", "Thanks!"],
        ["Rs 520 is approved.", "You are welcome."])

    assert "520" in out[: out.index("approve or reject")]
    assert out.index("approve or reject") < out.index("Rs 520 is approved.")
    assert out.index("Rs 520 is approved.") < out.index("You are welcome.")
    assert len(store.list_refunds()) == 1
    assert len(model.calls) == 3


def test_G8i_reject_needs_a_reason(
    log_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from copilot.logs import read_events

    out, store, model = refund_in_terminal(
        log_path, monkeypatch, capsys, ["reject", "", "   ", "Need a photo first"])

    assert out.count("Reason:") == 3
    assert store.list_refunds() == []
    approvals = [e for e in read_events(log_path) if e["event"] == "approval"]
    assert [(e["decision"], e["reason"]) for e in approvals] == [("reject", "Need a photo first")]
    assert len(model.calls) == 2


def test_G8_other_answers_are_asked_again(
    log_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    out, store, model = refund_in_terminal(
        log_path, monkeypatch, capsys, ["new", "exit", "maybe", " Reject ", "No photo"])

    assert out.count("approve or reject?") == 4
    assert store.list_refunds() == []
    assert "Your refund is done." in out  # the chat went on after the reject
    assert len(model.calls) == 2


@pytest.mark.parametrize("key", [EOFError, KeyboardInterrupt])
def test_G8_closing_the_program_pays_nothing(
    log_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    key: type[BaseException],
) -> None:
    from copilot.cli import run_chat

    store = new_store()
    model = FakeChatModel([refund_call("QB-1001", "F-102", "damaged")])
    agent = new_agent(model, store, log_path)
    typed = iter(["The milk in QB-1001 was spoiled"])

    def fake_input(prompt: str = "") -> str:
        for line in typed:
            return line
        raise key  # Ctrl+D or Ctrl+C while the refund waits

    monkeypatch.setattr("builtins.input", fake_input)

    run_chat(agent, str(log_path))  # ends normally, no error

    assert store.list_refunds() == []
    assert len(model.calls) == 1
