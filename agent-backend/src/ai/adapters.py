"""AI provider adapters — Claude, OpenAI, OpenRouter."""

from collections.abc import AsyncIterator
from typing import Any

import anthropic
from openai import AsyncOpenAI

from src.settings.config import AIProvider


OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

# Models that support extended thinking
_THINKING_MODELS = ("claude-sonnet", "claude-opus", "claude-3-7")


def _supports_thinking(model: str) -> bool:
    return any(m in model for m in _THINKING_MODELS)


async def stream_claude(
    provider: AIProvider,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    system: str | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Stream a response from Claude API, including extended thinking."""
    client = anthropic.AsyncAnthropic(api_key=provider.api_key)
    model = provider.model or "claude-sonnet-4-6"

    kwargs: dict[str, Any] = {
        "model": model,
        "max_tokens": 16000,
        "messages": messages,
        "stream": True,
    }
    if system:
        kwargs["system"] = system
    if tools:
        kwargs["tools"] = tools
    if _supports_thinking(model):
        kwargs["thinking"] = {"type": "enabled", "budget_tokens": 8000}

    current_tool_id: str | None = None

    async with client.messages.stream(**kwargs) as stream:
        async for event in stream:
            if not hasattr(event, "type"):
                continue

            if event.type == "content_block_start":
                cb = event.content_block
                if hasattr(cb, "type") and cb.type == "tool_use":
                    current_tool_id = cb.id
                    yield {"type": "tool_start", "name": cb.name, "id": cb.id}

            elif event.type == "content_block_delta":
                delta = event.delta
                if hasattr(delta, "text"):
                    yield {"type": "text", "content": delta.text}
                elif hasattr(delta, "thinking"):
                    yield {"type": "thinking", "content": delta.thinking}
                elif hasattr(delta, "partial_json"):
                    # Include which tool this input belongs to
                    yield {
                        "type": "tool_input",
                        "content": delta.partial_json,
                        "id": current_tool_id,
                    }

            elif event.type == "message_stop":
                yield {"type": "done"}


async def stream_openai(
    provider: AIProvider,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    system: str | None = None,
    base_url: str | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Stream a response from OpenAI-compatible API (OpenAI or OpenRouter)."""
    client = AsyncOpenAI(
        api_key=provider.api_key,
        base_url=base_url or "https://api.openai.com/v1",
    )

    all_messages = []
    if system:
        all_messages.append({"role": "system", "content": system})
    all_messages.extend(messages)

    kwargs: dict[str, Any] = {
        "model": provider.model or "gpt-4o",
        "messages": all_messages,
        "stream": True,
    }
    if tools:
        # OpenAI format uses "parameters" not "input_schema"
        kwargs["tools"] = [
            {
                "type": "function",
                "function": {
                    "name": t["name"],
                    "description": t.get("description", ""),
                    "parameters": t.get("input_schema", {"type": "object", "properties": {}}),
                },
            }
            for t in tools
        ]

    # Track tool call ids across streaming chunks (OpenAI only sends id in first chunk)
    tool_ids: dict[int, str] = {}  # index → id
    # Lock to one thinking source for the entire stream to prevent duplication
    thinking_source: str | None = None

    stream = await client.chat.completions.create(**kwargs)
    async for chunk in stream:
        delta = chunk.choices[0].delta if chunk.choices else None
        if delta is None:
            continue

        # Reasoning content — OpenRouter reasoning models.
        # Some models send the same content in multiple fields; lock to first source seen.
        extra: dict[str, Any] = getattr(delta, "model_extra", {}) or {}

        details_text = ""
        for detail in extra.get("reasoning_details") or []:
            if isinstance(detail, dict) and detail.get("type") == "reasoning.text":
                details_text += detail.get("text") or ""

        if details_text and (thinking_source in (None, "details")):
            thinking_source = "details"
            yield {"type": "thinking", "content": details_text}
        elif not details_text:
            rc = extra.get("reasoning_content") or getattr(delta, "reasoning_content", None)
            if rc and (thinking_source in (None, "reasoning_content")):
                thinking_source = "reasoning_content"
                yield {"type": "thinking", "content": rc}
            elif not rc:
                r = extra.get("reasoning") or getattr(delta, "reasoning", None)
                if r and (thinking_source in (None, "reasoning")):
                    thinking_source = "reasoning"
                    yield {"type": "thinking", "content": r}

        if delta.content:
            yield {"type": "text", "content": delta.content}

        if delta.tool_calls:
            for tc in delta.tool_calls:
                idx = getattr(tc, "index", 0) or 0
                # Capture id from the first chunk for this tool
                if tc.id:
                    tool_ids[idx] = tc.id
                tool_id = tool_ids.get(idx, f"call-{idx}")

                if tc.function and tc.function.name:
                    yield {"type": "tool_start", "name": tc.function.name, "id": tool_id}
                if tc.function and tc.function.arguments:
                    yield {"type": "tool_input", "content": tc.function.arguments, "id": tool_id}

    yield {"type": "done"}


async def stream_response(
    provider: AIProvider,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    system: str | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Route to the correct AI provider adapter."""
    if provider.provider == "claude":
        async for chunk in stream_claude(provider, messages, tools, system):
            yield chunk
    elif provider.provider == "openrouter":
        async for chunk in stream_openai(
            provider, messages, tools, system, base_url=OPENROUTER_BASE_URL
        ):
            yield chunk
    else:
        async for chunk in stream_openai(provider, messages, tools, system):
            yield chunk
