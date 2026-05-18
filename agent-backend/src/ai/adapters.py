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

    async with client.messages.stream(**kwargs) as stream:
        async for event in stream:
            if not hasattr(event, "type"):
                continue

            if event.type == "content_block_start":
                cb = event.content_block
                if hasattr(cb, "type") and cb.type == "tool_use":
                    yield {"type": "tool_start", "name": cb.name, "id": cb.id}

            elif event.type == "content_block_delta":
                delta = event.delta
                if hasattr(delta, "text"):
                    yield {"type": "text", "content": delta.text}
                elif hasattr(delta, "thinking"):
                    yield {"type": "thinking", "content": delta.thinking}
                elif hasattr(delta, "partial_json"):
                    yield {"type": "tool_input", "content": delta.partial_json}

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
        kwargs["tools"] = [{"type": "function", "function": t} for t in tools]

    stream = await client.chat.completions.create(**kwargs)
    async for chunk in stream:
        delta = chunk.choices[0].delta if chunk.choices else None
        if delta is None:
            continue
        # reasoning_content — supported by DeepSeek R1, some OpenRouter models
        reasoning = getattr(delta, "reasoning_content", None)
        if reasoning:
            yield {"type": "thinking", "content": reasoning}
        if delta.content:
            yield {"type": "text", "content": delta.content}
        if delta.tool_calls:
            for tc in delta.tool_calls:
                if tc.function.name:
                    yield {"type": "tool_start", "name": tc.function.name, "id": tc.id}
                if tc.function.arguments:
                    yield {"type": "tool_input", "content": tc.function.arguments}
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
