"""KiCad Agentic Studio — FastAPI backend."""

import json
import os
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from src.chat.projects_router import router as projects_router
from src.chat.router import router as chat_router
from src.chat.settings_router import router as settings_router
from src.mcp.client import get_mcp_client, init_mcp_client, shutdown_mcp_client
from src.settings.config import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Start MCP server subprocess on launch
    try:
        await init_mcp_client(settings.mcp_server_path)
        print(f"MCP server started: {settings.mcp_server_path}", flush=True)
    except Exception as e:
        print(f"Warning: MCP server failed to start: {e}", flush=True)
        print("KiCad tools will be unavailable until MCP server is running.", flush=True)
    yield
    # Shutdown MCP server on exit
    await shutdown_mcp_client()


app = FastAPI(
    title="KiCad Agentic Studio",
    description="AI-powered electronics design studio backend",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000", "http://localhost:5174"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat_router)
app.include_router(settings_router)
app.include_router(projects_router)


@app.get("/health")
async def health() -> dict:
    return {"status": "ok", "version": "0.1.0"}


@app.post("/api/mcp/tool")
async def call_mcp_tool(body: dict[str, Any]) -> dict[str, Any]:
    """Call an MCP tool directly — used by ThreeDViewer and SimulationPanel."""
    tool_name = body.get("tool")
    args = body.get("args", {})
    if not tool_name:
        raise HTTPException(status_code=400, detail="Missing 'tool' field")
    try:
        mcp = get_mcp_client()
        result = await mcp.call_tool(tool_name, args)
        # Try to parse result as JSON for structured data
        if isinstance(result, str):
            try:
                return json.loads(result)
            except Exception:
                return {"success": True, "result": result}
        return result if isinstance(result, dict) else {"success": True, "result": result}
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/api/files/serve")
@app.get("/api/files/serve/{filename}")
async def serve_file(path: str, filename: str = "") -> FileResponse:
    """Serve a local file — used by kicanvas to load .kicad_sch / .kicad_pcb files.

    Supports two URL forms:
      /api/files/serve?path=...
      /api/files/serve/foo.kicad_sch?path=...   ← kicanvas needs extension in URL
    """
    resolved = os.path.realpath(os.path.expanduser(path))
    if not os.path.exists(resolved):
        raise HTTPException(status_code=404, detail=f"File not found: {resolved}")
    if not os.path.isabs(resolved):
        raise HTTPException(status_code=400, detail="Path must be absolute")
    return FileResponse(resolved)
