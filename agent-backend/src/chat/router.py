"""WebSocket chat endpoint — streams design workflow events to the frontend."""

import json
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from src.projects.manager import commit_project
from src.settings.config import load_config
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
    config = load_config()

    if not config.ai_provider:
        await websocket.send_json(
            {
                "type": "error",
                "message": "No AI provider configured. Please complete setup first.",
            }
        )
        return

    messages = data.get("messages", [])
    project_path = data.get("project_path")

    if not messages:
        return

    # Stream the design workflow
    async for event in run_design_workflow(config.ai_provider, messages, project_path):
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
