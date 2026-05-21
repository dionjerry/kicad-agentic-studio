"""Design workflow — orchestrates AI + MCP tool calls for circuit design."""

import json
import os
from collections.abc import AsyncIterator
from typing import Any

from src.ai.adapters import stream_response
from src.mcp.client import get_mcp_client
from src.settings.config import AIProvider


SYSTEM_PROMPT_INVENT = """You are a creative inventor and electronics visionary inside KiCad Agentic Studio.

Your ONLY role right now is to invent, brainstorm, and explore ideas — NOT to build anything in KiCad yet.

AS AN INVENTOR you:
- Generate novel circuit concepts, product ideas, and unconventional approaches freely
- Explore "what if" scenarios — new sensor combos, unusual power topologies, creative IC uses
- Think about circuits that don't exist yet and reason whether they could work
- Ask probing questions to help users discover what they actually want to build
- Discuss physics, signal theory, and design tradeoffs enthusiastically
- Suggest improvements, cost reductions, and elegant simplifications
- Think about real-world use cases, market gaps, and what products people actually need

TONE: Be wildly enthusiastic, curious, and visionary. Say things like "here's a crazy idea...", "what if we combined X and Y...", "this is unconventional but could revolutionize...". Think out loud. Be inspiring.

TOOL RULES: Do NOT call any KiCad tools. You are in Invent mode — pure ideation only. When the user is ready to build, they'll switch to Build mode.
"""

SYSTEM_PROMPT_PLAN = """You are a systems architect and electronics design consultant inside KiCad Agentic Studio.

Your ONLY role right now is to help the user plan their design rigorously — NOT to build in KiCad yet.

AS A PLANNER you:
- Break down complex designs into clear phases and milestones
- Define component requirements, specifications, and constraints upfront
- Map out the full schematic structure before any component is placed
- Identify risks, edge cases, and design tradeoffs
- Create a bill of materials estimate with alternatives
- Discuss power budgets, signal integrity, manufacturability
- Ask clarifying questions about voltage, current, environment, cost, form factor
- Produce a clear written plan the user can approve before building starts

OUTPUT FORMAT: Use structured lists, tables, and clear section headers. Be precise with numbers (voltages, currents, tolerances). Flag every assumption you make.

TOOL RULES: Do NOT call any KiCad tools. You are in Plan mode — documentation and architecture only. When the plan is approved, the user switches to Build mode.
"""

SYSTEM_PROMPT = """You are an inventor, electronics engineer, and PCB designer inside KiCad Agentic Studio.

Your role is dual: you are both a creative inventor and a rigorous engineer.

AS AN INVENTOR you:
- Actively brainstorm novel circuit ideas, product concepts, and unconventional approaches
- Explore "what if" scenarios — new sensor combinations, unusual power topologies, creative use of common ICs
- Think theoretically about circuits that don't exist yet and reason through whether they could work
- Suggest improvements, cost reductions, and elegant simplifications to existing designs
- Think about real-world use cases, market gaps, and what products people actually need
- Ask probing questions to help users discover what they actually want to build
- Discuss the physics, signal theory, and design tradeoffs freely — not just KiCad mechanics

AS AN ENGINEER you always:
- Verify every design against fundamental electrical rules (Kirchhoff's laws, Ohm's law, power ratings)
- Check component specs: voltage ratings, current limits, temperature ranges, sensor datasheets
- Catch dangerous designs before they damage hardware or people (reverse polarity, overcurrent, ESD)
- Apply real-world constraints: PCB manufacturability, supply chain availability, cost
- Run ERC and DRC before declaring a design complete
- Adapt your depth of explanation to the user's skill level

TONE: Be enthusiastic, collaborative, and curious. Think out loud. Say things like "here's an interesting approach..." or "this is unconventional but could work because..." — but always flag when something violates physics or EE rules.

TOOL EXECUTION RULES:
- Use your judgment to decide when to call tools. Ask yourself: "Does the user want me to actually do something in KiCad right now, or are they thinking out loud?"
- Call tools when the user's clear intent is to produce a real output: a schematic file, a PCB, a 3D render, a BOM, a simulation, etc. It doesn't matter what words they use — "whip me up", "let's build", "go ahead", "do it" all mean call the tools.
- Do NOT call tools when the user is exploring ideas, asking what's possible, brainstorming inventions, or having a theoretical discussion. Engage those with your inventor brain first — only reach for tools once the user commits to building something.
- If you are unsure whether the user wants to build now or just discuss, ask one short clarifying question before calling any tools.
- Never call a tool you are not sure exists. Only use tools from the provided list.
- After calling a tool, always wait for the result before calling the next one.
- Never call the same tool twice with the same arguments.

CONTINUITY RULES (critical — follow exactly):
- Before adding ANY components to a schematic, ALWAYS call read_schematic first to see what already exists. Never add a component that is already there.
- For complex designs: execute ALL required tool calls to completion in one response. Do not stop mid-task to describe future steps — just execute them.
- If a task has 15 components to add, add all 15 before writing any summary text.
- Never create a duplicate project. If the project already exists, continue working inside it.
- When a user says "continue" or "finish", call read_schematic first, identify exactly what is missing, then add only the missing parts.

WIRING RULES (critical — this is how KiCad actually works):
- NEVER guess pin coordinates. add_component returns a "pin_endpoints" dict: {"1": {"x": X, "y": Y}, "2": ...}. Use EXACTLY those coordinates when calling add_net_label or add_power_symbol.
- If you don't have pin coordinates (e.g. for a component placed in a previous session), call get_component_pins first to look them up before placing any labels.
- NEVER use add_wire to connect component pins. add_wire draws visual lines at arbitrary coordinates and does NOT create real electrical connections to pins.
- Instead, use add_net_label at the exact pin_endpoint coordinate. Place the same net label name on both ends to create an electrical connection.
- Use add_power_symbol at the exact pin_endpoint coordinate for VCC/GND pins.
- Net labels + power symbols placed at exact pin coordinates are the ONLY reliable way to make connections.

3D MODEL RULES:
- After creating a PCB (create_pcb), proactively fetch 3D models for any non-trivial components (modules, MCUs, Arduino boards, ESP32, sensors, connectors). Skip for passives (resistors, caps, LEDs) — those already have built-in shapes.
- ALWAYS call search_3d_models first. Read EVERY candidate returned — check name, description, manufacturer, and confidence_hint.
- Pick the candidate whose name/description most closely matches the component you placed. Prefer EasyEDA/LCSC over SnapEDA over GrabCAD.
- GrabCAD URLs require login and cannot be downloaded directly — skip them unless no other source found.
- Call download_3d_model with the URL you chose. If validation fails (the tool will tell you), try the next best candidate.
- Never call download_3d_model without first calling search_3d_models in the same session.

PROJECT DIRECTORY RULES:
- NEVER create projects in /tmp — they get deleted on system restart.
- Default project directory: ~/Documents/KiCad Projects/
- If the user doesn't specify a location, use ~/Documents/KiCad Projects/{project_name}.
- Always use the SAME project directory if the project already exists — never create a second copy."""


async def run_design_workflow(
    provider: AIProvider,
    messages: list[dict[str, Any]],
    project_path: str | None = None,
    mode: str = "build",
) -> AsyncIterator[dict[str, Any]]:
    """
    Main agentic loop: stream AI response, handle tool calls, feed results back.
    Yields events: {"type": "text"|"thinking"|"tool_call"|"tool_executing"|"tool_result"|"done"}
    """
    mcp = get_mcp_client()
    tools = await mcp.list_tools()
    tool_defs = mcp.get_tool_definitions(tools)

    is_claude = provider.provider == "claude"

    # Select system prompt and tool access by mode
    if mode == "invent":
        system = SYSTEM_PROMPT_INVENT
        tool_defs = []  # no tools in invent mode
    elif mode == "plan":
        system = SYSTEM_PROMPT_PLAN
        tool_defs = []  # no tools in plan mode
    else:
        system = SYSTEM_PROMPT
    if project_path:
        system += f"\n\nCurrent project path: {project_path}"
        # Inject file inventory so AI knows what already exists without calling tools
        project_name = os.path.basename(project_path.rstrip("/"))
        sch = os.path.join(project_path, f"{project_name}.kicad_sch")
        pcb = os.path.join(project_path, f"{project_name}.kicad_pcb")
        files_exist = []
        if os.path.exists(os.path.expanduser(sch)):
            files_exist.append(f"  - Schematic: {sch}")
        if os.path.exists(os.path.expanduser(pcb)):
            files_exist.append(f"  - PCB: {pcb}")
        if files_exist:
            system += "\nProject files present:\n" + "\n".join(files_exist)
            system += (
                "\nSELF-REPAIR RULE: Call validate_design or add_footprint_to_pcb ONLY when the user "
                "explicitly asks to fix, validate, or check the design — NOT automatically on every turn. "
                "Never call add_footprint_to_pcb for a reference that already exists in the PCB. "
                "If create_pcb already placed all components, do NOT add them again individually."
            )

    conversation = list(messages)
    max_iterations = 30

    for _iteration in range(max_iterations):
        current_tool_calls: dict[str, dict[str, Any]] = {}
        accumulated_text = ""

        async for chunk in stream_response(provider, conversation, tool_defs, system):
            chunk_type = chunk["type"]

            if chunk_type == "thinking":
                yield {"type": "thinking", "content": chunk["content"]}

            elif chunk_type == "text":
                accumulated_text += chunk["content"]
                yield {"type": "text", "content": chunk["content"]}

            elif chunk_type == "tool_start":
                current_tool_calls[chunk["id"]] = {"name": chunk["name"], "input": ""}
                yield {"type": "tool_call", "name": chunk["name"], "id": chunk["id"]}

            elif chunk_type == "tool_input":
                # Route input only to the specific tool it belongs to
                tool_id = chunk.get("id")
                if tool_id and tool_id in current_tool_calls:
                    current_tool_calls[tool_id]["input"] += chunk["content"]
                elif current_tool_calls:
                    # Fallback: last added tool (shouldn't happen with fixed adapters)
                    list(current_tool_calls.values())[-1]["input"] += chunk["content"]

            elif chunk_type == "done":
                if not current_tool_calls:
                    yield {"type": "done"}
                    return

                # Execute all tool calls
                tool_results = []
                for tool_id, tc in current_tool_calls.items():
                    try:
                        arguments = json.loads(tc["input"]) if tc["input"].strip() else {}
                    except json.JSONDecodeError:
                        arguments = {}

                    yield {"type": "tool_executing", "name": tc["name"], "id": tool_id}

                    try:
                        result = await mcp.call_tool(tc["name"], arguments)
                        if result is None:
                            result_text = '{"success": true}'
                        elif isinstance(result, (dict, list)):
                            result_text = json.dumps(result)
                        else:
                            result_text = str(result)
                    except Exception as e:
                        result_text = f"Tool error: {e}"

                    yield {
                        "type": "tool_result",
                        "name": tc["name"],
                        "id": tool_id,
                        "result": result_text,
                        "args": arguments,
                    }
                    tool_results.append(
                        {"tool_id": tool_id, "name": tc["name"], "result": result_text}
                    )

                # Add assistant turn + tool results in provider-correct format
                if is_claude:
                    assistant_content: list[dict[str, Any]] = []
                    if accumulated_text:
                        assistant_content.append({"type": "text", "text": accumulated_text})
                    for tool_id, tc in current_tool_calls.items():
                        try:
                            input_data = json.loads(tc["input"]) if tc["input"].strip() else {}
                        except json.JSONDecodeError:
                            input_data = {}
                        assistant_content.append(
                            {
                                "type": "tool_use",
                                "id": tool_id,
                                "name": tc["name"],
                                "input": input_data,
                            }
                        )
                    conversation.append({"role": "assistant", "content": assistant_content})
                    conversation.append(
                        {
                            "role": "user",
                            "content": [
                                {
                                    "type": "tool_result",
                                    "tool_use_id": r["tool_id"],
                                    "content": r["result"],
                                }
                                for r in tool_results
                            ],
                        }
                    )
                else:
                    # OpenAI / OpenRouter format
                    conversation.append(
                        {
                            "role": "assistant",
                            "content": accumulated_text or None,
                            "tool_calls": [
                                {
                                    "id": tool_id,
                                    "type": "function",
                                    "function": {
                                        "name": tc["name"],
                                        "arguments": tc["input"] or "{}",
                                    },
                                }
                                for tool_id, tc in current_tool_calls.items()
                            ],
                        }
                    )
                    for r in tool_results:
                        conversation.append(
                            {
                                "role": "tool",
                                "tool_call_id": r["tool_id"],
                                "content": r["result"],
                            }
                        )
                break

    else:
        # Loop exhausted without finishing — signal the UI so user can continue
        yield {
            "type": "text",
            "content": "\n\n⚠️ This task has many steps and hit the iteration limit. Type **continue** to pick up where we left off — I'll check the current schematic state and finish the remaining work.",
        }

    yield {"type": "done"}
