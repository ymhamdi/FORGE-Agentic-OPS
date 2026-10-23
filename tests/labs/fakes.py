"""A scripted stand-in for OpenAI(), shared by the lab tests: no network, no API key."""

import copy
import json
from collections.abc import Iterable
from types import SimpleNamespace
from typing import Any

from openai.types.chat import ChatCompletion


def reply(content: str | None = None, *calls: tuple[str, str, dict[str, Any]]) -> ChatCompletion:
    """One scripted model reply: final text, or tool calls given as (id, name, args)."""
    tool_calls = [
        {"id": cid, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}
        for cid, name, args in calls
    ]
    message = {"role": "assistant", "content": content, "tool_calls": tool_calls or None}
    finish = "tool_calls" if tool_calls else "stop"
    return ChatCompletion.model_validate(
        {
            "id": "fake",
            "object": "chat.completion",
            "created": 0,
            "model": "fake",
            "choices": [{"index": 0, "finish_reason": finish, "message": message}],
        }
    )


def raw_call(call_id: str, name: str, arguments: str) -> ChatCompletion:
    """A reply with one tool call whose arguments string is sent as is, even if it isn't JSON."""
    scripted = reply(None, (call_id, name, {}))
    scripted.choices[0].message.tool_calls[0].function.arguments = arguments
    return scripted


class FakeClient:
    """Stands in for OpenAI(): replays scripted replies and records what each call was sent.

    A scripted exception is raised instead of returned, as the SDK does once its retries run out.
    """

    def __init__(self, replies: Iterable[ChatCompletion | Exception]) -> None:
        self._replies = iter(replies)
        self.calls: list[dict[str, Any]] = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, *, messages: list[dict[str, Any]], **kwargs: object) -> ChatCompletion:
        # Copy: the loop keeps appending to the same list after this call returns.
        self.calls.append({"messages": copy.deepcopy(messages), **kwargs})
        scripted = next(self._replies, None)
        assert scripted is not None, "the loop called the model more times than scripted"
        if isinstance(scripted, Exception):
            raise scripted
        return scripted


class FakeAsyncClient(FakeClient):
    """Stands in for AsyncOpenAI(): the same script, behind an awaitable create()."""

    def __init__(self, replies: Iterable[ChatCompletion | Exception]) -> None:
        super().__init__(replies)
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._acreate))

    async def _acreate(self, *, messages: list[dict[str, Any]], **kwargs: object) -> ChatCompletion:
        return self._create(messages=messages, **kwargs)
