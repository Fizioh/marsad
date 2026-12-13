"""Agents that answer the evaluation questions through the Marsad MCP tools.

An agent gets the question text and an MCP client connected to the frozen server, and
returns a :class:`Transcript`: its final text and every tool call it made.

- :class:`OracleAgent` replays the stored oracle call and derives the answer the way
  :mod:`marsad.evals.build` did. It needs no model: it checks the suite itself and
  gives the score a perfect agent would get (100 %).
- :class:`AnthropicAgent` asks a model of the Anthropic API (``pip install
  'marsad[eval]'``, credentials from the environment). Other providers can be added
  as classes with the same ``answer`` method.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

from mcp import Client

from marsad.evals.questions import CANNOT_ANSWER, Question, derive

SYSTEM_PROMPT = """\
You answer questions about Earth observation satellites and the sea with the Marsad \
tools. Use the tools to get every fact you give; never guess a time, a count or a \
satellite. Times are UTC. When the tools cannot answer (unsupported satellite, invalid \
input, data not available), say so instead of guessing. End your reply with the ANSWER \
line in the exact format the question asks for.\
"""

#: Most tool calls an agent may make for one question.
MAX_TOOL_CALLS = 12


@dataclass
class ToolCall:
    name: str
    arguments: dict[str, Any]
    is_error: bool


@dataclass
class Transcript:
    final_text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    error: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0


class Agent(Protocol):
    name: str

    async def answer(self, question: Question, client: Client) -> Transcript: ...


async def _call(client: Client, name: str, arguments: dict[str, Any]) -> tuple[bool, str, Any]:
    result = await client.call_tool(name, arguments)
    text = "\n".join(getattr(block, "text", "") for block in result.content)
    return bool(result.is_error), text, result.structured_content


class OracleAgent:
    """Replays the reference tool call of each question."""

    name = "oracle"

    async def answer(self, question: Question, client: Client) -> Transcript:
        started = time.monotonic()
        call = question.oracle
        is_error, _, structured = await _call(client, call.tool, call.arguments)
        transcript = Transcript(tool_calls=[ToolCall(call.tool, call.arguments, is_error)])
        if question.category == "cannot_answer":
            answer: Any = CANNOT_ANSWER if is_error else None
        elif is_error:
            answer = None
        else:
            answer = derive(question.category, (structured or {}).get("result", []))
        transcript.final_text = f"ANSWER: {json.dumps(answer)}"
        transcript.seconds = time.monotonic() - started
        return transcript


class AnthropicAgent:
    """A model of the Anthropic API, given the MCP tools as client tools."""

    def __init__(self, model: str, effort: str | None = None, max_tokens: int = 16000):
        try:
            import anthropic
        except ImportError as exc:  # pragma: no cover - depends on the extra
            raise SystemExit("install the eval extra: pip install 'marsad[eval]'") from exc
        self._anthropic = anthropic
        self.client = anthropic.Anthropic()
        self.model = model
        self.effort = effort
        self.max_tokens = max_tokens
        self.name = model if effort is None else f"{model} (effort {effort})"

    async def answer(self, question: Question, client: Client) -> Transcript:
        started = time.monotonic()
        listed = await client.list_tools()
        tools = [
            {
                "name": tool.name,
                "description": tool.description or "",
                "input_schema": tool.input_schema,
            }
            for tool in listed.tools
        ]
        system = SYSTEM_PROMPT
        if client.instructions:
            system += "\n\nInstructions of the Marsad server:\n" + client.instructions
        messages: list[dict[str, Any]] = [{"role": "user", "content": question.question}]
        extra: dict[str, Any] = {}
        if self.effort:
            extra["output_config"] = {"effort": self.effort}
        transcript = Transcript()
        try:
            while True:
                response = self.client.messages.create(
                    model=self.model,
                    max_tokens=self.max_tokens,
                    system=system,
                    tools=tools,
                    messages=messages,
                    **extra,
                )
                transcript.input_tokens += response.usage.input_tokens
                transcript.output_tokens += response.usage.output_tokens
                messages.append({"role": "assistant", "content": response.content})
                if response.stop_reason == "refusal":
                    transcript.error = "the model declined to answer"
                    break
                uses = [block for block in response.content if block.type == "tool_use"]
                if response.stop_reason != "tool_use" or not uses:
                    transcript.final_text = "\n".join(
                        block.text for block in response.content if block.type == "text"
                    )
                    if response.stop_reason == "max_tokens":
                        transcript.error = "the answer was cut at max_tokens"
                    break
                if len(transcript.tool_calls) + len(uses) > MAX_TOOL_CALLS:
                    transcript.error = f"more than {MAX_TOOL_CALLS} tool calls"
                    break
                results = []
                for use in uses:
                    is_error, text, _ = await _call(client, use.name, dict(use.input))
                    transcript.tool_calls.append(ToolCall(use.name, dict(use.input), is_error))
                    results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": use.id,
                            "content": text,
                            "is_error": is_error,
                        }
                    )
                messages.append({"role": "user", "content": results})
        except self._anthropic.APIError as exc:
            transcript.error = f"API error: {exc}"
        transcript.seconds = time.monotonic() - started
        return transcript
