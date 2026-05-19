"""KiCad Agentic Studio — FastAPI backend."""

import json
import os
import re
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response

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


@app.post("/api/pcb/render-2d")
async def pcb_render_2d(body: dict[str, Any]) -> dict[str, Any]:
    """Render a .kicad_pcb to a 2D PNG using kicad-cli and return the output path."""
    import subprocess, shutil
    pcb_path = os.path.realpath(os.path.expanduser(body.get("pcb_path", "")))
    if not os.path.exists(pcb_path):
        raise HTTPException(status_code=404, detail=f"PCB not found: {pcb_path}")

    cli = shutil.which("kicad-cli") or "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"
    if not os.path.exists(cli):
        raise HTTPException(status_code=503, detail="kicad-cli not found")

    output_path = pcb_path.replace(".kicad_pcb", "_2d.png")
    result = subprocess.run(
        [cli, "pcb", "render", "--output", output_path,
         "--width", "1920", "--height", "1080",
         "--background", "opaque",
         pcb_path],
        capture_output=True, text=True, timeout=60,
    )
    if result.returncode != 0 or not os.path.exists(output_path):
        raise HTTPException(status_code=500, detail=result.stderr or "Render failed")
    return {"success": True, "output_path": output_path}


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

    # Board outline — try gr_rect first, then gr_line extents, then footprint bbox
    board_w, board_h = 50.0, 40.0
    rect_m = re.search(
        r"\(gr_rect\s*\(start\s+([-\d.]+)\s+([-\d.]+)\)\s*\(end\s+([-\d.]+)\s+([-\d.]+)\)", content
    )
    if rect_m:
        board_w = abs(float(rect_m.group(3)) - float(rect_m.group(1)))
        board_h = abs(float(rect_m.group(4)) - float(rect_m.group(2)))
    else:
        # Try gr_line extents on Edge.Cuts layer
        edge_xs, edge_ys = [], []
        for m in re.finditer(r"\(gr_line\s*\(start\s+([-\d.]+)\s+([-\d.]+)\)\s*\(end\s+([-\d.]+)\s+([-\d.]+)\)", content):
            edge_xs += [float(m.group(1)), float(m.group(3))]
            edge_ys += [float(m.group(2)), float(m.group(4))]
        if edge_xs:
            board_w = max(edge_xs) - min(edge_xs)
            board_h = max(edge_ys) - min(edge_ys)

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


def _fix_fp_properties(content: str) -> str:
    """Inject missing (at) and (layer) into KiCad 10 footprint property/fp_text blocks.

    KiCad 10 drops (at) and (layer) from footprint property elements AND from
    fp_text elements.  kicanvas reads t.layer.name and crashes when layer is absent.

    Strategy: collect each block, inject sensible defaults if (layer) is missing.
    For fp_text blocks using template variables like "${REFERENCE}", strip them
    entirely — they're export placeholders, not real visible text.
    """
    _PROP_LAYER = {"Reference": "F.SilkS", "Value": "F.Fab"}
    _PROP_AT    = {"Reference": "-1.27",   "Value": "1.27"}
    _PROP_RE    = re.compile(r'^(\t+)\(property\s+"([^"]+)"\s+"([^"]*)"')
    _FPTEXT_RE  = re.compile(r'^(\t+)\(fp_text\s+\S+\s+"?([^"]*)"?')
    _POINT_RE   = re.compile(r'^\t+\(point\b')
    _PAD_RE     = re.compile(r'^(\t+)\(pad\b')

    lines = content.splitlines(keepends=True)
    out: list[str] = []
    i = 0

    def collect_block(start: int) -> tuple[list[str], int]:
        block: list[str] = [lines[start]]
        depth = lines[start].count("(") - lines[start].count(")")
        j = start + 1
        while j < len(lines) and depth > 0:
            block.append(lines[j])
            depth += lines[j].count("(") - lines[j].count(")")
            j += 1
        return block, j

    while i < len(lines):
        line = lines[i]

        # ── (point …) multi-line blocks — KiCad 10 footprint field, unknown to kicanvas
        if _POINT_RE.match(line):
            _, i = collect_block(i)  # discard entire block
            continue

        # ── (pad …) blocks — inject (at 0 0) if missing (KiCad 10 omits it)
        mp = _PAD_RE.match(line)
        if mp:
            indent = mp.group(1)
            block, i = collect_block(i)
            if "(at " not in "".join(block):
                inject = f'{indent}\t(at 0 0)\n'
                out.append(block[0])
                out.append(inject)
                out.extend(block[1:])
            else:
                out.extend(block)
            continue

        # ── (property "Name" "Value" …) blocks ──────────────────────────────
        m = _PROP_RE.match(line)
        if m:
            indent, prop_name = m.group(1), m.group(2)
            block, i = collect_block(i)
            if "(layer " not in "".join(block):
                layer = _PROP_LAYER.get(prop_name, "F.Fab")
                at_y  = _PROP_AT.get(prop_name, "0")
                inject = f'{indent}\t(at 0 {at_y})\n{indent}\t(layer "{layer}")\n'
                out.append(block[0])
                out.append(inject)
                out.extend(block[1:])
            else:
                out.extend(block)
            continue

        # ── (fp_text type "value" …) blocks ─────────────────────────────────
        m2 = _FPTEXT_RE.match(line)
        if m2:
            indent, fp_val = m2.group(1), m2.group(2)
            block, i = collect_block(i)
            block_text = "".join(block)
            # Template-variable text (${REFERENCE} etc.) — strip entirely; they
            # are export-only placeholders and kicanvas cannot render them anyway.
            if "${" in block_text:
                continue
            if "(layer " not in block_text:
                inject = f'{indent}\t(at 0 0)\n{indent}\t(layer "F.Fab")\n'
                out.append(block[0])
                out.append(inject)
                out.extend(block[1:])
            else:
                out.extend(block)
            continue

        out.append(line)
        i += 1

    return "".join(out)


def _strip_kicanvas_compat(content: str) -> str:
    """Normalise KiCad 9/10 PCB/SCH content so kicanvas can parse it.

    kicanvas targets the KiCad 8 schema.  Newer KiCad 10 files include fields
    it doesn't understand:
      - (generator_version …) — unknown field, spams warnings
      - standalone (uuid "…") children — breaks property parsing
      - (plotfptext …) — unknown PCBPlotParams field
      - (duplicate_pad_numbers_are_jumpers …) — unknown footprint attr
      - (embedded_fonts …) — unknown footprint field
      - (remove_unused_layers …) — unknown pad field
      - (fp_text user "${…}") blocks without (layer) → crash in FpTextPainter
      - (property …) blocks without (layer)           → same crash
    """
    # Pass 1 — line-level strips
    _STRIP_STARTS = (
        "(generator_version ",
        "(plotfptext ",
        "(duplicate_pad_numbers_are_jumpers ",
        "(embedded_fonts ",
        "(remove_unused_layers ",
    )
    out: list[str] = []
    for line in content.splitlines(keepends=True):
        s = line.strip()
        if any(s.startswith(p) for p in _STRIP_STARTS):
            continue
        # standalone (uuid "…") — breaks property parsing in kicanvas
        if re.match(r'^\(uuid "[0-9a-fA-F\-]+"\)$', s):
            continue
        out.append(line)

    # Pass 2 — inject missing (at)/(layer) into KiCad 10 property and fp_text blocks
    return _fix_fp_properties("".join(out))


@app.get("/api/files/serve")
@app.get("/api/files/serve/{filename}")
async def serve_file(path: str, filename: str = "") -> Response:
    """Serve a local file — used by kicanvas to load .kicad_sch / .kicad_pcb files.

    Supports two URL forms:
      /api/files/serve?path=...
      /api/files/serve/foo.kicad_sch?path=...   ← kicanvas needs extension in URL

    For KiCad text files (.kicad_pcb / .kicad_sch / .kicad_mod) the content is
    pre-processed to strip KiCad 9/10 fields that kicanvas does not yet understand.
    """
    resolved = os.path.realpath(os.path.expanduser(path))
    if not os.path.exists(resolved):
        raise HTTPException(status_code=404, detail=f"File not found: {resolved}")
    if not os.path.isabs(resolved):
        raise HTTPException(status_code=400, detail="Path must be absolute")

    ext = resolved.rsplit(".", 1)[-1].lower() if "." in resolved else ""
    if ext in ("kicad_pcb", "kicad_sch", "kicad_mod"):
        with open(resolved, encoding="utf-8") as f:
            raw = f.read()
        return Response(content=_strip_kicanvas_compat(raw), media_type="text/plain; charset=utf-8")

    return FileResponse(resolved)
