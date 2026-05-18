"""Design workflow — orchestrates AI + MCP tool calls for circuit design."""

import json
from collections.abc import AsyncIterator
from typing import Any

from src.ai.adapters import stream_response
from src.mcp.client import get_mcp_client
from src.settings.config import AIProvider


SYSTEM_PROMPT = """You are an expert electronics engineer and PCB designer working inside KiCad Agentic Studio.

You help users design real electronic circuits. When a user describes a circuit, you:
1. Reason through the design requirements
2. Select appropriate components
3. Use the available KiCad tools to create real schematic and PCB files
4. Run DRC to validate the design
5. Explain your decisions clearly

You adapt your explanations to the user's apparent skill level — detailed for beginners, concise for experts.
Always use the available tools to take action, not just describe what could be done."""


async def run_design_workflow(
    provider: AIProvider,
    messages: list[dict[str, Any]],
    project_path: str | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """
    Main agentic loop: stream AI response, handle tool calls, feed results back.
    Yields events: {"type": "text"|"tool_call"|"tool_result"|"done", ...}
    """
    mcp = get_mcp_client()
    tools = await mcp.list_tools()
    tool_defs = mcp.get_tool_definitions(tools)

    system = SYSTEM_PROMPT
    if project_path:
        system += f"\n\nCurrent project path: {project_path}"

    conversation = list(messages)
    max_iterations = 10

    for _ in range(max_iterations):
        current_tool_calls: dict[str, dict[str, Any]] = {}
        accumulated_text = ""

        async for chunk in stream_response(provider, conversation, tool_defs, system):
            chunk_type = chunk["type"]

            if chunk_type == "thinking":
                # Forward thinking chunks straight to the client — don't add to conversation
                yield {"type": "thinking", "content": chunk["content"]}

            elif chunk_type == "text":
                accumulated_text += chunk["content"]
                yield {"type": "text", "content": chunk["content"]}

            elif chunk_type == "tool_start":
                current_tool_calls[chunk["id"]] = {"name": chunk["name"], "input": ""}
                yield {"type": "tool_call", "name": chunk["name"], "id": chunk["id"]}

            elif chunk_type == "tool_input":
                for tc in current_tool_calls.values():
                    tc["input"] += chunk["content"]

            elif chunk_type == "done":
                if not current_tool_calls:
                    yield {"type": "done"}
                    return

                # Execute all tool calls
                tool_results = []
                for tool_id, tc in current_tool_calls.items():
                    try:
                        arguments = json.loads(tc["input"]) if tc["input"] else {}
                    except json.JSONDecodeError:
                        arguments = {}

                    yield {"type": "tool_executing", "name": tc["name"], "id": tool_id}

                    try:
                        result = await mcp.call_tool(tc["name"], arguments)
                        result_text = str(result) if result else "Tool executed successfully"
                    except Exception as e:
                        result_text = f"Tool error: {e}"

                    yield {
                        "type": "tool_result",
                        "name": tc["name"],
                        "id": tool_id,
                        "result": result_text,
                    }
                    tool_results.append(
                        {"tool_id": tool_id, "name": tc["name"], "result": result_text}
                    )

                # Add assistant message + tool results to conversation
                assistant_content: list[dict[str, Any]] = []
                if accumulated_text:
                    assistant_content.append({"type": "text", "text": accumulated_text})
                for tool_id, tc in current_tool_calls.items():
                    try:
                        input_data = json.loads(tc["input"]) if tc["input"] else {}
                    except json.JSONDecodeError:
                        input_data = {}
                    assistant_content.append(
                        {"type": "tool_use", "id": tool_id, "name": tc["name"], "input": input_data}
                    )

                conversation.append({"role": "assistant", "content": assistant_content})

                tool_result_content = [
                    {"type": "tool_result", "tool_use_id": r["tool_id"], "content": r["result"]}
                    for r in tool_results
                ]
                conversation.append({"role": "user", "content": tool_result_content})
                break

    yield {"type": "done"}
