"""WebSocket chat endpoint — streams design workflow events to the frontend."""

import json
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from src.projects.manager import commit_project
from src.settings.config import AIProvider, load_config
from src.workflows.design import run_design_workflow


router = APIRouter(prefix="/chat", tags=["chat"])


@router.websocket("/ws")
async def chat_websocket(websocket: WebSocket) -> None:
    await websocket.accept()

    try:
        while True:
            raw = await websocket.receive_text()
            data = json.loads(raw)

            msg_type = data.get("type")

            if msg_type == "message":
                await _handle_message(websocket, data)
            elif msg_type == "ping":
                await websocket.send_json({"type": "pong"})

    except WebSocketDisconnect:
        pass
    except Exception as e:
        import contextlib

        async with contextlib.AsyncExitStack():
            with contextlib.suppress(Exception):
                await websocket.send_json({"type": "error", "message": str(e)})


async def _handle_message(websocket: WebSocket, data: dict[str, Any]) -> None:
    # Support session-provided credentials — the UI sends api_key with each message
    session_provider = data.get("provider")
    session_key = data.get("api_key")
    session_model = data.get("model")

    if session_provider and session_key:
        provider = AIProvider(
            provider=session_provider,
            api_key=session_key,
            model=session_model
            or ("claude-sonnet-4-6" if session_provider == "claude" else "gpt-4o"),
        )
    else:
        config = load_config()
        provider = config.ai_provider

    if not provider:
        await websocket.send_json(
            {
                "type": "error",
                "message": "No AI provider configured. Open Settings and enter your API key.",
            }
        )
        return

    messages = data.get("messages", [])
    project_path = data.get("project_path")
    mode = data.get("mode", "build")

    if not messages:
        return

    # Stream the design workflow
    async for event in run_design_workflow(provider, messages, project_path, mode):
        await websocket.send_json(event)

    # Auto-commit if there's an active project
    if project_path:
        try:
            last_user_msg = next(
                (m["content"] for m in reversed(messages) if m["role"] == "user"), "design update"
            )
            summary = last_user_msg[:60] if isinstance(last_user_msg, str) else "design update"
            commit_project(project_path, f"Auto-commit: {summary}")
        except Exception:
            pass
