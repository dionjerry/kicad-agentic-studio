"""Schematic generation tools — create and edit .kicad_sch files programmatically."""

import json
import logging
import os
import re
import subprocess
from typing import Any
import uuid

from fastmcp import FastMCP

from kicad_mcp.utils.kicad_cli import KiCadCLIManager

logger = logging.getLogger(__name__)

_cli_manager = KiCadCLIManager()

# Minimal blank schematic (KiCad 7+ S-expression format)
_BLANK_SCHEMATIC = (
    "(kicad_sch\n"
    "\t(version 20231120)\n"
    '\t(generator "kicad_agentic_studio")\n'
    '\t(generator_version "1.0")\n'
    '\t(uuid "{uuid}")\n'
    '\t(paper "A4")\n'
    "\t(lib_symbols\n"
    "\t)\n"
    "\t(sheet_instances\n"
    '\t\t(path "/"\n'
    '\t\t\t(page "1")\n'
    "\t\t)\n"
    "\t)\n"
    ")\n"
)

# Minimal .kicad_pro project file
_BLANK_PROJECT = """\
{{
  "board": {{}},
  "libraries": {{}},
  "meta": {{
    "filename": "{name}.kicad_pro",
    "version": 1
  }},
  "net_settings": {{}},
  "pcbnew": {{}},
  "schematic": {{
    "legacy_lib_dir": "",
    "legacy_lib_list": []
  }},
  "sheets": [],
  "text_variables": {{}}
}}
"""

_POWER_LIB_MAP = {
    "GND": "power:GND",
    "VCC": "power:VCC",
    "VDD": "power:VDD",
    "+5V": "power:+5V",
    "+3V3": "power:+3V3",
    "+3.3V": "power:+3V3",
    "+12V": "power:+12V",
    "-12V": "power:-12V",
    "PWR_FLAG": "power:PWR_FLAG",
}


_KICAD_SYM_DIRS = [
    "/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols",
    "/usr/share/kicad/symbols",
    "C:/Program Files/KiCad/10.0/share/kicad/symbols",
]


def _find_sym_library(lib_name: str) -> str | None:
    """Find the .kicad_sym file for a library name (e.g. 'Device' or 'power')."""
    for sym_dir in _KICAD_SYM_DIRS:
        candidate = os.path.join(sym_dir, f"{lib_name}.kicad_sym")
        if os.path.exists(candidate):
            return candidate
    return None


def _extract_symbol_def(lib_name: str, symbol_name: str) -> str | None:
    """Extract a symbol definition from a .kicad_sym file, re-indented for embedding.

    In .kicad_sym, top-level symbols use 1 tab. In a schematic's lib_symbols,
    they need 2 tabs. This adds one extra tab level to every line.
    """
    lib_path = _find_sym_library(lib_name)
    if not lib_path:
        return None

    with open(lib_path) as f:
        content = f.read()

    # Top-level symbols in .kicad_sym are indented with a single tab
    search = f'\t(symbol "{symbol_name}"'
    start = content.find(search)
    if start == -1:
        return None

    # Extract full block by tracking paren depth
    depth = 0
    end = start
    for i, ch in enumerate(content[start:]):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                end = start + i + 1
                break

    raw_block = content[start:end]
    lines = raw_block.splitlines()

    # Rename symbol key from "Name" to "lib_name:Name"
    lines[0] = f'\t\t(symbol "{lib_name}:{symbol_name}"'
    # Add one extra tab to all subsequent lines (they were 2+ tabs, now 3+)
    result_lines = [lines[0]]
    for line in lines[1:]:
        result_lines.append("\t" + line)

    return "\n".join(result_lines)


def _ensure_lib_symbol_embedded(content: str, lib_id: str) -> str:
    """Add a symbol definition to lib_symbols if not already present."""
    if f'(symbol "{lib_id}"' in content:
        return content

    parts = lib_id.split(":", 1)
    if len(parts) != 2:
        return content
    lib_name, symbol_name = parts

    sym_def = _extract_symbol_def(lib_name, symbol_name)
    if not sym_def:
        logger.warning(f"Could not find symbol definition for {lib_id}")
        return content

    # Insert inside (lib_symbols\n\t) — before the closing tab+paren
    marker = "\t(lib_symbols\n\t)"
    if marker in content:
        return content.replace(marker, f"\t(lib_symbols\n{sym_def}\n\t)", 1)

    return content


def _read_schematic(sch_path: str) -> str:
    with open(sch_path) as f:
        return f.read()


def _write_schematic(sch_path: str, content: str) -> None:
    with open(sch_path, "w") as f:
        f.write(content)


def _get_pin_numbers(lib_name: str, symbol_name: str) -> list[str]:
    """Return pin number strings for a symbol, e.g. ['1', '2']."""
    lib_path = _find_sym_library(lib_name)
    if not lib_path:
        return []
    with open(lib_path) as f:
        content = f.read()
    search = f'\t(symbol "{symbol_name}"'
    start = content.find(search)
    if start == -1:
        return []
    depth = 0
    end = start
    for i, ch in enumerate(content[start:]):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                end = start + i + 1
                break
    block = content[start:end]
    return re.findall(r'\(number "(\w+)"', block)


def _get_schematic_uuid(sch_path: str) -> str:
    """Extract the top-level uuid from a schematic file."""
    content = _read_schematic(sch_path)
    m = re.search(r'\(uuid "([^"]+)"', content)
    return m.group(1) if m else str(uuid.uuid4())


def _insert_before_closing(content: str, element: str) -> str:
    """Insert an element before the final closing paren of the kicad_sch block."""
    idx = content.rfind(")")
    if idx == -1:
        return content + "\n" + element
    return content[:idx] + element + "\n" + content[idx:]


# ---------------------------------------------------------------------------
# Tool implementations (module-level for direct testability)
# ---------------------------------------------------------------------------


def create_schematic_project(project_dir: str, project_name: str) -> dict[str, Any]:
    """Create a new KiCad project with a blank schematic.

    Args:
        project_dir: Directory where the project folder will be created.
        project_name: Name of the project (used for filenames).
    """
    project_path = os.path.join(project_dir, project_name)
    os.makedirs(project_path, exist_ok=True)

    sch_path = os.path.join(project_path, f"{project_name}.kicad_sch")
    pro_path = os.path.join(project_path, f"{project_name}.kicad_pro")

    _write_schematic(sch_path, _BLANK_SCHEMATIC.replace("{uuid}", str(uuid.uuid4())))

    with open(pro_path, "w") as f:
        f.write(_BLANK_PROJECT.format(name=project_name))

    logger.info(f"Created project: {project_path}")
    return {
        "success": True,
        "project_path": project_path,
        "schematic_path": sch_path,
        "project_file": pro_path,
    }


def add_component(
    schematic_path: str,
    lib_id: str,
    reference: str,
    value: str,
    x: float,
    y: float,
    unit: int = 1,
) -> dict[str, Any]:
    """Add a component symbol to a schematic.

    Args:
        schematic_path: Full path to the .kicad_sch file.
        lib_id: KiCad library identifier, e.g. "Device:R" or "Device:LED".
        reference: Reference designator, e.g. "R1", "C2", "U1".
        value: Component value, e.g. "10k", "100nF", "ATmega328P".
        x: X coordinate in schematic units.
        y: Y coordinate in schematic units.
        unit: Unit number for multi-unit symbols (default 1).
    """
    if not os.path.exists(schematic_path):
        return {"success": False, "error": f"Schematic not found: {schematic_path}"}

    parts = lib_id.split(":", 1)
    pin_numbers = _get_pin_numbers(parts[0], parts[1]) if len(parts) == 2 else []

    comp_uuid = uuid.uuid4()
    pin_lines = "\n".join(
        f'\t\t(pin "{p}"\n\t\t\t(uuid "{uuid.uuid4()}")\n\t\t)' for p in pin_numbers
    )
    project_name = os.path.splitext(os.path.basename(schematic_path))[0]
    sch_uuid = _get_schematic_uuid(schematic_path)

    element = (
        f"\t(symbol\n"
        f'\t\t(lib_id "{lib_id}")\n'
        f"\t\t(at {x} {y} 0)\n"
        f"\t\t(unit {unit})\n"
        f"\t\t(exclude_from_sim no)\n"
        f"\t\t(in_bom yes)\n"
        f"\t\t(on_board yes)\n"
        f"\t\t(dnp no)\n"
        f'\t\t(uuid "{comp_uuid}")\n'
        f'\t\t(property "Reference" "{reference}"\n'
        f"\t\t\t(at {x + 1.016} {y - 1.27} 0)\n"
        f"\t\t\t(effects\n"
        f"\t\t\t\t(font\n"
        f"\t\t\t\t\t(size 1.27 1.27)\n"
        f"\t\t\t\t)\n"
        f"\t\t\t)\n"
        f"\t\t)\n"
        f'\t\t(property "Value" "{value}"\n'
        f"\t\t\t(at {x} {y + 1.27} 0)\n"
        f"\t\t\t(effects\n"
        f"\t\t\t\t(font\n"
        f"\t\t\t\t\t(size 1.27 1.27)\n"
        f"\t\t\t\t)\n"
        f"\t\t\t)\n"
        f"\t\t)\n" + (f"{pin_lines}\n" if pin_lines else "") + f"\t\t(instances\n"
        f'\t\t\t(project "{project_name}"\n'
        f'\t\t\t\t(path "/{sch_uuid}"\n'
        f'\t\t\t\t\t(reference "{reference}")\n'
        f"\t\t\t\t\t(unit {unit})\n"
        f"\t\t\t\t)\n"
        f"\t\t\t)\n"
        f"\t\t)\n"
        f"\t)"
    )

    content = _read_schematic(schematic_path)
    content = _ensure_lib_symbol_embedded(content, lib_id)
    content = _insert_before_closing(content, element)
    _write_schematic(schematic_path, content)

    logger.info(f"Added component {reference} ({lib_id}) to {schematic_path}")
    return {
        "success": True,
        "reference": reference,
        "lib_id": lib_id,
        "value": value,
        "x": x,
        "y": y,
    }


def add_wire(
    schematic_path: str,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
) -> dict[str, Any]:
    """Draw a wire between two points in a schematic.

    Args:
        schematic_path: Full path to the .kicad_sch file.
        x1: Start X coordinate.
        y1: Start Y coordinate.
        x2: End X coordinate.
        y2: End Y coordinate.
    """
    if not os.path.exists(schematic_path):
        return {"success": False, "error": f"Schematic not found: {schematic_path}"}

    element = (
        f"\t(wire\n"
        f"\t\t(pts\n"
        f"\t\t\t(xy {x1} {y1}) (xy {x2} {y2})\n"
        f"\t\t)\n"
        f"\t\t(stroke\n"
        f"\t\t\t(width 0)\n"
        f"\t\t\t(type solid)\n"
        f"\t\t)\n"
        f'\t\t(uuid "{uuid.uuid4()}")\n'
        f"\t)"
    )

    content = _read_schematic(schematic_path)
    content = _insert_before_closing(content, element)
    _write_schematic(schematic_path, content)

    logger.info(f"Added wire ({x1},{y1}) -> ({x2},{y2}) to {schematic_path}")
    return {"success": True, "x1": x1, "y1": y1, "x2": x2, "y2": y2}


def add_power_symbol(
    schematic_path: str,
    net_name: str,
    x: float,
    y: float,
) -> dict[str, Any]:
    """Add a power symbol (VCC, GND, +3V3, etc.) to a schematic.

    Args:
        schematic_path: Full path to the .kicad_sch file.
        net_name: Power net name, e.g. "VCC", "GND", "+3V3", "+5V".
        x: X coordinate.
        y: Y coordinate.
    """
    if not os.path.exists(schematic_path):
        return {"success": False, "error": f"Schematic not found: {schematic_path}"}

    lib_id = _POWER_LIB_MAP.get(net_name.upper(), f"power:{net_name}")

    parts = lib_id.split(":", 1)
    pin_numbers = _get_pin_numbers(parts[0], parts[1]) if len(parts) == 2 else ["1"]
    comp_uuid = uuid.uuid4()
    pin_lines = "\n".join(
        f'\t\t(pin "{p}"\n\t\t\t(uuid "{uuid.uuid4()}")\n\t\t)' for p in pin_numbers
    )
    project_name = os.path.splitext(os.path.basename(schematic_path))[0]
    sch_uuid = _get_schematic_uuid(schematic_path)

    element = (
        f"\t(symbol\n"
        f'\t\t(lib_id "{lib_id}")\n'
        f"\t\t(at {x} {y} 0)\n"
        f"\t\t(unit 1)\n"
        f"\t\t(exclude_from_sim no)\n"
        f"\t\t(in_bom yes)\n"
        f"\t\t(on_board yes)\n"
        f"\t\t(dnp no)\n"
        f'\t\t(uuid "{comp_uuid}")\n'
        f'\t\t(property "Reference" "#PWR"\n'
        f"\t\t\t(at {x} {y - 1.27} 0)\n"
        f"\t\t\t(effects\n"
        f"\t\t\t\t(font\n"
        f"\t\t\t\t\t(size 1.27 1.27)\n"
        f"\t\t\t\t)\n"
        f"\t\t\t\t(hide yes)\n"
        f"\t\t\t)\n"
        f"\t\t)\n"
        f'\t\t(property "Value" "{net_name}"\n'
        f"\t\t\t(at {x} {y + 1.27} 0)\n"
        f"\t\t\t(effects\n"
        f"\t\t\t\t(font\n"
        f"\t\t\t\t\t(size 1.27 1.27)\n"
        f"\t\t\t\t)\n"
        f"\t\t\t)\n"
        f"\t\t)\n" + (f"{pin_lines}\n" if pin_lines else "") + f"\t\t(instances\n"
        f'\t\t\t(project "{project_name}"\n'
        f'\t\t\t\t(path "/{sch_uuid}"\n'
        f'\t\t\t\t\t(reference "#PWR")\n'
        f"\t\t\t\t\t(unit 1)\n"
        f"\t\t\t\t)\n"
        f"\t\t\t)\n"
        f"\t\t)\n"
        f"\t)"
    )

    content = _read_schematic(schematic_path)
    content = _ensure_lib_symbol_embedded(content, lib_id)
    content = _insert_before_closing(content, element)
    _write_schematic(schematic_path, content)

    logger.info(f"Added power symbol {net_name} at ({x},{y}) to {schematic_path}")
    return {"success": True, "net_name": net_name, "lib_id": lib_id, "x": x, "y": y}


def add_net_label(
    schematic_path: str,
    net_name: str,
    x: float,
    y: float,
    angle: float = 0,
) -> dict[str, Any]:
    """Add a net label to a schematic wire.

    Args:
        schematic_path: Full path to the .kicad_sch file.
        net_name: Net name for the label, e.g. "SDA", "SCL", "TX", "RX".
        x: X coordinate (should be on a wire endpoint).
        y: Y coordinate.
        angle: Rotation angle in degrees (0, 90, 180, 270).
    """
    if not os.path.exists(schematic_path):
        return {"success": False, "error": f"Schematic not found: {schematic_path}"}

    element = (
        f'\t(label "{net_name}"\n'
        f"\t\t(at {x} {y} {angle})\n"
        f"\t\t(fields_autoplaced yes)\n"
        f"\t\t(effects\n"
        f"\t\t\t(font\n"
        f"\t\t\t\t(size 1.27 1.27)\n"
        f"\t\t\t)\n"
        f"\t\t\t(justify left bottom)\n"
        f"\t\t)\n"
        f'\t\t(uuid "{uuid.uuid4()}")\n'
        f"\t)"
    )

    content = _read_schematic(schematic_path)
    content = _insert_before_closing(content, element)
    _write_schematic(schematic_path, content)

    logger.info(f"Added net label '{net_name}' at ({x},{y}) to {schematic_path}")
    return {"success": True, "net_name": net_name, "x": x, "y": y}


def run_erc(schematic_path: str) -> dict[str, Any]:
    """Run Electrical Rules Check (ERC) on a schematic via kicad-cli.

    Args:
        schematic_path: Full path to the .kicad_sch file.
    """
    if not os.path.exists(schematic_path):
        return {"success": False, "error": f"Schematic not found: {schematic_path}"}

    cli_path = _cli_manager.find_kicad_cli()
    if not cli_path:
        return {
            "success": False,
            "error": "kicad-cli not found. Please install KiCad and ensure kicad-cli is in PATH.",
        }

    output_dir = os.path.dirname(schematic_path)
    report_path = os.path.join(output_dir, "erc_report.json")

    try:
        result = subprocess.run(
            [cli_path, "sch", "erc", "--format", "json", "--output", report_path, schematic_path],
            capture_output=True,
            text=True,
            timeout=60,
        )
    except subprocess.TimeoutExpired:
        return {"success": False, "error": "ERC timed out after 60 seconds"}
    except Exception as e:
        return {"success": False, "error": str(e)}

    violations = []
    error_count = 0
    warning_count = 0

    if os.path.exists(report_path):
        try:
            with open(report_path) as f:
                report = json.load(f)
            violations = report.get("violations", [])
            for v in violations:
                sev = v.get("severity", "").lower()
                if sev == "error":
                    error_count += 1
                elif sev == "warning":
                    warning_count += 1
        except (json.JSONDecodeError, KeyError):
            pass

    return {
        "success": True,
        "return_code": result.returncode,
        "errors": error_count,
        "warnings": warning_count,
        "violations": violations,
        "stdout": result.stdout,
        "stderr": result.stderr,
    }


def read_schematic(schematic_path: str) -> dict[str, Any]:
    """Read the raw content of a .kicad_sch file.

    Args:
        schematic_path: Full path to the .kicad_sch file.
    """
    if not os.path.exists(schematic_path):
        return {"success": False, "error": f"Schematic not found: {schematic_path}"}

    content = _read_schematic(schematic_path)

    component_count = len(re.findall(r"\(symbol\s*\n\s*\(lib_id", content))
    wire_count = len(re.findall(r"\(wire\b", content))
    label_count = len(re.findall(r"\(label\b", content))

    return {
        "success": True,
        "content": content,
        "stats": {
            "components": component_count,
            "wires": wire_count,
            "labels": label_count,
            "size_bytes": len(content.encode()),
        },
    }


# ---------------------------------------------------------------------------
# MCP registration
# ---------------------------------------------------------------------------


def register_schematic_tools(mcp: FastMCP) -> None:
    """Register schematic generation tools with the MCP server."""
    mcp.tool()(create_schematic_project)
    mcp.tool()(add_component)
    mcp.tool()(add_wire)
    mcp.tool()(add_power_symbol)
    mcp.tool()(add_net_label)
    mcp.tool()(run_erc)
    mcp.tool()(read_schematic)
