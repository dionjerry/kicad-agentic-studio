"""KiCad Agentic Studio — FastAPI backend."""

import json
import os
import re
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


@app.get("/api/pcb/board-data")
async def pcb_board_data(path: str) -> dict[str, Any]:
    """Parse a .kicad_pcb file and return 3D geometry data for the interactive viewer.

    Returns board outline, component positions, pad locations, and copper layers.
    """
    resolved = os.path.realpath(os.path.expanduser(path))
    if not os.path.exists(resolved):
        raise HTTPException(status_code=404, detail=f"PCB file not found: {resolved}")

    with open(resolved) as f:
        content = f.read()

    # Board outline from Edge.Cuts rectangle
    board_w, board_h = 50.0, 40.0
    rect_m = re.search(
        r"\(gr_rect\s*\(start\s+([\d.]+)\s+([\d.]+)\)\s*\(end\s+([\d.]+)\s+([\d.]+)\)", content
    )
    if rect_m:
        board_w = float(rect_m.group(3)) - float(rect_m.group(1))
        board_h = float(rect_m.group(4)) - float(rect_m.group(2))

    # Parse placed footprints
    components: list[dict[str, Any]] = []
    fp_pattern = re.compile(r'\(footprint\s+"([^"]+)"', re.MULTILINE)
    ref_pattern = re.compile(r'\(property\s+"Reference"\s+"([^"]+)"')
    val_pattern = re.compile(r'\(property\s+"Value"\s+"([^"]+)"')
    at_pattern = re.compile(r"^\s*\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+([-\d.]+))?\)", re.MULTILINE)
    pad_pattern = re.compile(
        r'\(pad\s+"?([^"\s)]+)"?\s+(thru_hole|smd|np_thru_hole)\s+(\w+)'
        r".*?\(at\s+([-\d.]+)\s+([-\d.]+)\)"
        r".*?\(size\s+([\d.]+)\s+([\d.]+)\)",
        re.DOTALL,
    )

    pos = 0
    while True:
        m = fp_pattern.search(content, pos)
        if not m:
            break
        fp_id = m.group(1)
        # Walk forward to find the closing paren of this footprint block
        start = m.start()
        depth, end = 0, start
        for i, ch in enumerate(content[start:]):
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    end = start + i + 1
                    break
        if end <= start:
            pos = m.end()
            continue
        block = content[start:end]

        ref_m = ref_pattern.search(block)
        val_m = val_pattern.search(block)
        at_m = at_pattern.search(block)
        ref = ref_m.group(1) if ref_m else "?"
        value = val_m.group(1) if val_m else "?"
        x = float(at_m.group(1)) if at_m else 0.0
        y = float(at_m.group(2)) if at_m else 0.0
        angle = float(at_m.group(3)) if (at_m and at_m.group(3)) else 0.0

        # Parse pads within this footprint
        pads: list[dict[str, Any]] = []
        for pm in pad_pattern.finditer(block):
            pads.append(
                {
                    "number": pm.group(1),
                    "type": pm.group(2),
                    "shape": pm.group(3),
                    "x": x + float(pm.group(4)),
                    "y": y + float(pm.group(5)),
                    "w": float(pm.group(6)),
                    "h": float(pm.group(7)),
                }
            )

        components.append(
            {
                "reference": ref,
                "value": value,
                "footprint": fp_id,
                "x": x,
                "y": y,
                "angle": angle,
                "pads": pads,
            }
        )
        pos = end

    return {
        "success": True,
        "board": {"width": board_w, "height": board_h, "thickness": 1.6},
        "components": components,
    }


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
