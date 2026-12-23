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
