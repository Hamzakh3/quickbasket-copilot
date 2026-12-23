"""A scripted chat model for tests. It never uses the network."""

from collections.abc import Callable, Sequence
from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import Runnable, RunnableLambda
from langchain_core.tools import BaseTool
from pydantic import PrivateAttr


def tool_call(name: str, args: dict[str, Any], call_id: str = "call_1") -> AIMessage:
    """Make a scripted reply that asks for one tool."""
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": call_id}])


class FakeChatModel(BaseChatModel):
    """Return scripted replies in order and record the messages of every call.

    `replies` holds plain text, AIMessages (see `tool_call`) or errors. A scripted
    error is raised instead of a reply, so tests can make the model fail.
    `structured` holds the objects returned through `with_structured_output`.
    """

    _replies: list[str | AIMessage | Exception] = PrivateAttr()
    _structured: list[Any] = PrivateAttr()
    _calls: list[list[BaseMessage]] = PrivateAttr()
    _tools: list[Any] = PrivateAttr()

    def __init__(
        self, replies: Sequence[str | AIMessage | Exception] = (), structured: Sequence[Any] = ()
    ) -> None:
        super().__init__()
        self._replies = list(replies)
        self._structured = list(structured)
        self._calls = []
        self._tools = []

    @property
    def calls(self) -> list[list[BaseMessage]]:
        """The list of messages received in each call, oldest first."""
        return self._calls

    @property
    def bound_tools(self) -> list[Any]:
        """The tools given in the last `bind_tools` call."""
        return self._tools

    @property
    def _llm_type(self) -> str:
        return "fake-chat-model"

    def bind_tools(
        self,
        tools: Sequence[dict[str, Any] | type | Callable[..., Any] | BaseTool],
        *,
        tool_choice: str | None = None,
        **kwargs: Any,
    ) -> Runnable[Any, AIMessage]:
        self._tools = list(tools)
        return self

    def with_structured_output(
        self, schema: dict[str, Any] | type, *, include_raw: bool = False, **kwargs: Any
    ) -> Runnable[Any, Any]:
        def reply(model_input: Any) -> Any:
            self._record(self._convert_input(model_input).to_messages())
            return self._next(self._structured, "structured object")

        return RunnableLambda(reply)

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        self._record(messages)
        reply = self._next(self._replies, "reply")
        if isinstance(reply, Exception):
            raise reply
        # A copy, so middleware that edits a message cannot change the script.
        message = AIMessage(reply) if isinstance(reply, str) else reply.model_copy(deep=True)
        return ChatResult(generations=[ChatGeneration(message=message)])

    def _record(self, messages: list[BaseMessage]) -> None:
        self._calls.append([message.model_copy(deep=True) for message in messages])

    @staticmethod
    def _next(script: list[Any], kind: str) -> Any:
        if not script:
            raise AssertionError(f"FakeChatModel has no scripted {kind} left")
        return script.pop(0)
