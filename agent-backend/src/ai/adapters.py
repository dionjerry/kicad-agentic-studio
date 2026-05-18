"""AI provider adapters — Claude, OpenAI, OpenRouter."""

from collections.abc import AsyncIterator
from typing import Any

import anthropic
from openai import AsyncOpenAI

from src.settings.config import AIProvider


OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


async def stream_claude(
    provider: AIProvider,
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    system: str | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Stream a response from Claude API."""
    client = anthropic.AsyncAnthropic(api_key=provider.api_key)

    kwargs: dict[str, Any] = {
        "model": provider.model or "claude-opus-4-5",
        "max_tokens": 8096,
        "messages": messages,
        "stream": True,
    }
    if system:
        kwargs["system"] = system
    if tools:
        kwargs["tools"] = tools

    async with client.messages.stream(**kwargs) as stream:
        async for event in stream:
            if hasattr(event, "type"):
                if event.type == "content_block_delta":
                    if hasattr(event.delta, "text"):
                        yield {"type": "text", "content": event.delta.text}
                    elif hasattr(event.delta, "partial_json"):
                        yield {"type": "tool_input", "content": event.delta.partial_json}
                elif event.type == "content_block_start":
                    if (
                        hasattr(event.content_block, "type")
                        and event.content_block.type == "tool_use"
                    ):
                        yield {
                            "type": "tool_start",
                            "name": event.content_block.name,
                            "id": event.content_block.id,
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
        kwargs["tools"] = [{"type": "function", "function": t} for t in tools]

    stream = await client.chat.completions.create(**kwargs)
    async for chunk in stream:
        delta = chunk.choices[0].delta if chunk.choices else None
        if delta is None:
            continue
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
