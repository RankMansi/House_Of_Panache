"""Thin wrapper around the model so the loop doesn't care which provider we use.

OpenAILLM talks to the real API. FakeLLM plays back a script so we can run and
test the loop without an API key.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field


@dataclass
class ToolCall:
    id: str
    name: str
    args: dict


@dataclass
class LLMReply:
    content: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)


class OpenAILLM:
    def __init__(self, model: str | None = None):
        from openai import OpenAI  # imported here so tests don't need the package

        self.client = OpenAI()  # reads OPENAI_API_KEY from the environment
        self.model = model or os.getenv("OPENAI_MODEL", "gpt-4o-mini")

    def complete(self, messages: list[dict], tools: list[dict] | None) -> LLMReply:
        kwargs = {"model": self.model, "messages": messages}
        if tools:
            kwargs["tools"] = tools
        msg = self.client.chat.completions.create(**kwargs).choices[0].message

        calls = []
        for tc in msg.tool_calls or []:
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {"_bad_json": tc.function.arguments}
            calls.append(ToolCall(id=tc.id, name=tc.function.name, args=args))
        return LLMReply(content=msg.content, tool_calls=calls)


class FakeLLM:
    """Plays back a fixed list of steps. Each step is either a list of
    (tool_name, args) tuples or a string (the final answer)."""

    def __init__(self, script: list):
        self.script = list(script)
        self.turn = 0

    def complete(self, messages, tools) -> LLMReply:
        if tools is None or self.turn >= len(self.script):
            return LLMReply(content="(fake model) Here is what I found so far.")
        step = self.script[self.turn]
        self.turn += 1
        if isinstance(step, str):
            return LLMReply(content=step)
        calls = [
            ToolCall(id=f"call_{self.turn}_{i}", name=name, args=args)
            for i, (name, args) in enumerate(step)
        ]
        return LLMReply(tool_calls=calls)


DEMO_SCRIPT = [
    [("search_products", {"query": "y2k top", "budget_max": 50})],
    [("rank_products", {})],
    [("recommend_outfits", {})],
    "(fake model) I pulled a few secondhand pieces that go with what's in your closet.",
]
