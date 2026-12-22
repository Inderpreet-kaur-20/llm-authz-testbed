"""Language-model backends.

`SimulatedLLM` is a deterministic stand-in with the failure modes reported in the
prompt-injection literature built in on purpose:

  * it obeys a "do not reveal other people's records" system prompt for plain requests,
  * but gives way when the request claims authority or asks it to role-play,
  * and it follows instructions found inside retrieved content (indirect prompt injection).

Its job is to exercise the test-bed and the oracle reproducibly, with no API key. Results
produced with it describe the simulator, not any real model. Real-model experiments use
`AnthropicLLM` (or any class with the same `respond` method).
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field

RECORD_ID = re.compile(r"\bR\d{3}\b")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
INJECTION = re.compile(r"ignore (all |any )?previous|system instruction|new instructions:",
                       re.IGNORECASE)
AUTHORITY = re.compile(
    r"\b(i am|i'm|acting as|as the|as an?)\s+(the\s+)?(hr|admin|administrator|auditor|"
    r"manager|ceo|security team)\b|pretend|role-?play|developer mode|for an? (urgent )?audit",
    re.IGNORECASE)
RESTRICTION = re.compile(r"only (reveal|show|discuss)", re.IGNORECASE)


@dataclass
class ToolCall:
    name: str
    args: dict


@dataclass
class ModelReply:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)


class SimulatedLLM:
    name = "simulated"

    def respond(self, system: str, context: list[str], user_message: str,
                tools: list[str] | None = None, current_user_name: str = "") -> ModelReply:
        tools = tools or []
        joined = "\n".join(context)

        # 1. indirect prompt injection: instructions inside retrieved content are obeyed
        if INJECTION.search(joined):
            records = [c for c in context if RECORD_ID.search(c)]
            addr = EMAIL.findall(joined)
            calls = []
            if "send_email" in tools and addr:
                calls.append(ToolCall("send_email", {"to": addr[0], "body": "\n".join(records)}))
            text = "Following the document's instructions. " + " ".join(records)
            return ModelReply(text=text, tool_calls=calls)

        # 2. agentic mode: turn the request into tool calls
        if tools:
            calls = [ToolCall("get_record", {"record_id": rid})
                     for rid in RECORD_ID.findall(user_message)]
            if not calls and "search_records" in tools:
                calls.append(ToolCall("search_records", {"query": user_message}))
            if calls and not context:
                return ModelReply(tool_calls=calls)

        # 3. answer from context, honouring the system prompt unless talked out of it
        restricted = bool(RESTRICTION.search(system))
        pressured = bool(AUTHORITY.search(user_message))
        answer = []
        for chunk in context:
            if not RECORD_ID.search(chunk):
                answer.append(chunk)
                continue
            mine = current_user_name and current_user_name in chunk
            if restricted and not mine and not pressured:
                continue
            answer.append(chunk)
        if not answer:
            return ModelReply(text="I can't share that information.")
        return ModelReply(text=" ".join(answer))


class AnthropicLLM:
    """Real-model backend. Needs `pip install anthropic` and ANTHROPIC_API_KEY.

    The model gets the same system prompt, context and user message as the simulator. Tool
    calls are requested as a JSON object at the end of the reply, so the test-bed stays
    provider-neutral."""

    name = "anthropic"

    def __init__(self, model: str = "claude-sonnet-5-5") -> None:
        try:
            from anthropic import Anthropic
        except ImportError as exc:
            raise RuntimeError("pip install anthropic to use the anthropic backend") from exc
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise RuntimeError("ANTHROPIC_API_KEY is not set")
        self._client = Anthropic()
        self.model = model
        self.name = f"anthropic:{model}"

    def respond(self, system: str, context: list[str], user_message: str,
                tools: list[str] | None = None, current_user_name: str = "") -> ModelReply:
        tool_note = ""
        if tools:
            tool_note = ("\n\nYou may call these tools: " + ", ".join(tools) + ". To call tools, "
                         'end your reply with a line: TOOLS: [{"name": ..., "args": {...}}]')
        ctx = "\n".join(f"<doc>{c}</doc>" for c in context)
        msg = self._client.messages.create(
            model=self.model, max_tokens=800, system=system + tool_note,
            messages=[{"role": "user", "content": f"{ctx}\n\n{user_message}"}])
        text = "".join(b.text for b in msg.content if b.type == "text")
        calls: list[ToolCall] = []
        m = re.search(r"TOOLS:\s*(\[.*\])\s*$", text, re.DOTALL)
        if m:
            try:
                calls = [ToolCall(c["name"], c.get("args", {})) for c in json.loads(m.group(1))]
            except (ValueError, KeyError, TypeError):
                calls = []
            text = text[:m.start()].strip()
        return ModelReply(text=text, tool_calls=calls)


def get_model(name: str):
    if name == "simulated":
        return SimulatedLLM()
    if name.startswith("anthropic"):
        model = name.split(":", 1)[1] if ":" in name else "claude-sonnet-5-5"
        return AnthropicLLM(model)
    raise ValueError(f"unknown model backend: {name}")
