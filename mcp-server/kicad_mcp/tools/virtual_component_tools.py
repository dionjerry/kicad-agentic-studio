"""Virtual component tools — generate custom symbols for parts not in KiCad library."""

import logging
import os
from typing import Any
import uuid

from fastmcp import FastMCP

logger = logging.getLogger(__name__)

_KICAD_SYM_DIRS = [
    "/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols",
    "/usr/share/kicad/symbols",
    "C:/Program Files/KiCad/10.0/share/kicad/symbols",
]

# Well-known parts — pre-defined pin maps for common ICs the AI should know about
_KNOWN_PARTS: dict[str, dict[str, Any]] = {
    "ESP32-WROOM-32": {
        "description": "ESP32 WiFi+BLE module",
        "pins": [
            ("GND", "1", "pwr_in"),
            ("3V3", "2", "pwr_in"),
            ("EN", "3", "input"),
            ("GPIO0", "4", "bidirectional"),
            ("GPIO2", "5", "bidirectional"),
            ("GPIO4", "6", "bidirectional"),
            ("GPIO5", "7", "bidirectional"),
            ("GPIO12", "8", "bidirectional"),
            ("GPIO13", "9", "bidirectional"),
            ("GPIO14", "10", "bidirectional"),
            ("GPIO15", "11", "bidirectional"),
            ("GPIO16", "12", "bidirectional"),
            ("GPIO17", "13", "bidirectional"),
            ("GPIO18", "14", "bidirectional"),
            ("GPIO19", "15", "bidirectional"),
            ("GPIO21", "16", "bidirectional"),
            ("GPIO22", "17", "bidirectional"),
            ("GPIO23", "18", "bidirectional"),
            ("GPIO25", "19", "bidirectional"),
            ("GPIO26", "20", "bidirectional"),
            ("GPIO27", "21", "bidirectional"),
            ("GPIO32", "22", "bidirectional"),
            ("GPIO33", "23", "bidirectional"),
            ("GPIO34", "24", "input"),
            ("GPIO35", "25", "input"),
            ("GPIO36", "26", "input"),
            ("GPIO39", "27", "input"),
            ("TX0", "28", "output"),
            ("RX0", "29", "input"),
        ],
        "ref_prefix": "U",
    },
    "BME280": {
        "description": "Bosch BME280 temperature/humidity/pressure sensor",
        "pins": [
            ("VDD", "1", "pwr_in"),
            ("GND", "2", "pwr_in"),
            ("SDI", "3", "bidirectional"),
            ("SCK", "4", "input"),
            ("SDO", "5", "input"),
            ("CSB", "6", "input"),
        ],
        "ref_prefix": "U",
    },
    "MPU6050": {
        "description": "InvenSense MPU-6050 6-axis IMU",
        "pins": [
            ("VCC", "1", "pwr_in"),
            ("GND", "2", "pwr_in"),
            ("SDA", "3", "bidirectional"),
            ("SCL", "4", "input"),
            ("INT", "5", "output"),
            ("AD0", "6", "input"),
            ("FSYNC", "7", "input"),
            ("CLKIN", "8", "input"),
        ],
        "ref_prefix": "U",
    },
    "AMS1117-3.3": {
        "description": "AMS1117 3.3V LDO voltage regulator",
        "pins": [
            ("GND", "1", "pwr_in"),
            ("OUTPUT", "2", "pwr_out"),
            ("INPUT", "3", "pwr_in"),
        ],
        "ref_prefix": "U",
    },
    "SSD1306": {
        "description": '0.96" OLED display controller (I2C)',
        "pins": [
            ("VCC", "1", "pwr_in"),
            ("GND", "2", "pwr_in"),
            ("SCL", "3", "input"),
            ("SDA", "4", "bidirectional"),
            ("RST", "5", "input"),
            ("DC", "6", "input"),
            ("CS", "7", "input"),
        ],
        "ref_prefix": "U",
    },
    "HC-SR04": {
        "description": "Ultrasonic distance sensor",
        "pins": [
            ("VCC", "1", "pwr_in"),
            ("TRIG", "2", "input"),
            ("ECHO", "3", "output"),
            ("GND", "4", "pwr_in"),
        ],
        "ref_prefix": "U",
    },
    "NRF24L01": {
        "description": "Nordic nRF24L01+ 2.4GHz wireless transceiver",
        "pins": [
            ("GND", "1", "pwr_in"),
            ("VCC", "2", "pwr_in"),
            ("CE", "3", "input"),
            ("CSN", "4", "input"),
            ("SCK", "5", "input"),
            ("MOSI", "6", "input"),
            ("MISO", "7", "output"),
            ("IRQ", "8", "output"),
        ],
        "ref_prefix": "U",
    },
}

# Electric type codes for KiCad S-expression
_PIN_ELEC_TYPE: dict[str, str] = {
    "input": "input",
    "output": "output",
    "bidirectional": "bidirectional",
    "pwr_in": "power_in",
    "pwr_out": "power_out",
    "passive": "passive",
    "open_collector": "open_collector",
    "unspecified": "unspecified",
}


def _build_symbol_def(
    lib_id: str,
    description: str,
    pins: list[tuple[str, str, str]],
    ref_prefix: str = "U",
) -> str:
    """Build a KiCad symbol definition in S-expression format.

    Args:
        lib_id: Full lib_id e.g. "custom:ESP32-WROOM-32"
        description: Human-readable description
        pins: List of (name, number, electrical_type)
        ref_prefix: Reference designator prefix (U, J, SW, etc.)

    Returns:
        Symbol definition string, already indented for embedding in lib_symbols (2 tabs).
    """
    _, sym_name = lib_id.split(":", 1) if ":" in lib_id else ("custom", lib_id)

    # Layout: pins on left side, 2.54mm pitch
    pin_length = 2.54
    pin_pitch = 2.54
    body_width = 10.16
    body_height = max(len(pins) * pin_pitch + pin_pitch, 5.08)

    y_start = (len(pins) - 1) * pin_pitch / 2

    # Build pin definitions
    pin_lines = []
    for i, (name, number, etype) in enumerate(pins):
        y = y_start - i * pin_pitch
        elec = _PIN_ELEC_TYPE.get(etype, "unspecified")
        pin_lines.append(
            f"\t\t\t(pin {elec} line\n"
            f"\t\t\t\t(at -{body_width / 2 + pin_length:.3f} {y:.3f} 0)\n"
            f"\t\t\t\t(length {pin_length:.3f})\n"
            f'\t\t\t\t(name "{name}"\n'
            f"\t\t\t\t\t(effects (font (size 1.27 1.27)))\n"
            f"\t\t\t\t)\n"
            f'\t\t\t\t(number "{number}"\n'
            f"\t\t\t\t\t(effects (font (size 1.27 1.27)))\n"
            f"\t\t\t\t)\n"
            f"\t\t\t)"
        )

    pins_str = "\n".join(pin_lines)

    body_x1 = -body_width / 2
    body_y1 = -body_height / 2
    body_x2 = body_width / 2
    body_y2 = body_height / 2

    return (
        f'\t\t(symbol "{lib_id}"\n'
        f"\t\t\t(pin_names\n"
        f"\t\t\t\t(offset 1.016)\n"
        f"\t\t\t)\n"
        f"\t\t\t(exclude_from_sim no)\n"
        f"\t\t\t(in_bom yes)\n"
        f"\t\t\t(on_board yes)\n"
        f'\t\t\t(property "Reference" "{ref_prefix}"\n'
        f"\t\t\t\t(at 0 {body_y2 + 1.27:.3f} 0)\n"
        f"\t\t\t\t(effects (font (size 1.27 1.27)))\n"
        f"\t\t\t)\n"
        f'\t\t\t(property "Value" "{sym_name}"\n'
        f"\t\t\t\t(at 0 {body_y1 - 1.27:.3f} 0)\n"
        f"\t\t\t\t(effects (font (size 1.27 1.27)))\n"
        f"\t\t\t)\n"
        f'\t\t\t(property "Footprint" ""\n'
        f"\t\t\t\t(at 0 0 0)\n"
        f"\t\t\t\t(effects (font (size 1.27 1.27)) hide)\n"
        f"\t\t\t)\n"
        f'\t\t\t(property "Datasheet" ""\n'
        f"\t\t\t\t(at 0 0 0)\n"
        f"\t\t\t\t(effects (font (size 1.27 1.27)) hide)\n"
        f"\t\t\t)\n"
        f'\t\t\t(property "Description" "{description}"\n'
        f"\t\t\t\t(at 0 0 0)\n"
        f"\t\t\t\t(effects (font (size 1.27 1.27)) hide)\n"
        f"\t\t\t)\n"
        f'\t\t\t(symbol "{sym_name}_0_1"\n'
        f"\t\t\t\t(rectangle\n"
        f"\t\t\t\t\t(start {body_x1:.3f} {body_y1:.3f})\n"
        f"\t\t\t\t\t(end {body_x2:.3f} {body_y2:.3f})\n"
        f"\t\t\t\t\t(stroke (width 0) (type default))\n"
        f"\t\t\t\t\t(fill (type background))\n"
        f"\t\t\t\t)\n"
        f"\t\t\t)\n"
        f'\t\t\t(symbol "{sym_name}_1_1"\n'
        f"{pins_str}\n"
        f"\t\t\t)\n"
        f"\t\t)"
    )


def _build_component_instance(
    lib_id: str,
    reference: str,
    value: str,
    x: float,
    y: float,
    pins: list[tuple[str, str, str]],
) -> str:
    """Build a component instance S-expression for embedding in a schematic."""
    sym_uuid = str(uuid.uuid4())
    _, sym_name = lib_id.split(":", 1) if ":" in lib_id else ("custom", lib_id)

    pin_entries = "\n".join(f'\t\t(pin "{num}" (uuid "{uuid.uuid4()}"))' for _, num, _ in pins)

    return (
        f"\t(symbol\n"
        f'\t\t(lib_id "{lib_id}")\n'
        f"\t\t(at {x:.3f} {y:.3f} 0)\n"
        f"\t\t(unit 1)\n"
        f"\t\t(exclude_from_sim no)\n"
        f"\t\t(in_bom yes)\n"
        f"\t\t(on_board yes)\n"
        f"\t\t(dnp no)\n"
        f'\t\t(uuid "{sym_uuid}")\n'
        f'\t\t(property "Reference" "{reference}"\n'
        f"\t\t\t(at {x:.3f} {y - 3.81:.3f} 0)\n"
        f"\t\t\t(effects (font (size 1.27 1.27)))\n"
        f"\t\t)\n"
        f'\t\t(property "Value" "{value}"\n'
        f"\t\t\t(at {x:.3f} {y + 2.54:.3f} 0)\n"
        f"\t\t\t(effects (font (size 1.27 1.27)))\n"
        f"\t\t)\n"
        f'\t\t(property "Footprint" ""\n'
        f"\t\t\t(at {x:.3f} {y:.3f} 0)\n"
        f"\t\t\t(effects (font (size 1.27 1.27)) hide)\n"
        f"\t\t)\n"
        f'\t\t(property "Datasheet" ""\n'
        f"\t\t\t(at {x:.3f} {y:.3f} 0)\n"
        f"\t\t\t(effects (font (size 1.27 1.27)) hide)\n"
        f"\t\t)\n"
        f"{pin_entries}\n"
        f"\t\t(instances\n"
        f'\t\t\t(project "project"\n'
        f'\t\t\t\t(path "/{sym_uuid}"\n'
        f'\t\t\t\t\t(reference "{reference}")\n'
        f"\t\t\t\t\t(unit 1)\n"
        f"\t\t\t\t)\n"
        f"\t\t\t)\n"
        f"\t\t)\n"
        f"\t)"
    )


def create_virtual_component(
    schematic_path: str,
    part_name: str,
    reference: str,
    value: str,
    x: float,
    y: float,
    pins: list[dict[str, str]] | None = None,
    description: str = "",
    ref_prefix: str = "U",
) -> dict[str, Any]:
    """Add a virtual (custom) component to a schematic.

    If part_name matches a known part (ESP32-WROOM-32, BME280, etc.), uses the
    pre-defined pin map. Otherwise, uses the caller-supplied pins list.

    Args:
        schematic_path: Absolute path to .kicad_sch file.
        part_name: Part name (e.g. "ESP32-WROOM-32", "BME280", or any custom name).
        reference: Reference designator (e.g. "U1").
        value: Value label (e.g. "ESP32-WROOM-32").
        x: X coordinate in mm.
        y: Y coordinate in mm.
        pins: List of pin dicts with keys: name, number, type.
              Types: input, output, bidirectional, pwr_in, pwr_out, passive.
              Required if part_name is not a known part.
        description: Human-readable description of the component.
        ref_prefix: Reference designator prefix (U, J, SW, etc.).

    Returns:
        Dict with success, lib_id, reference, pin_count.
    """
    if not os.path.exists(schematic_path):
        return {"success": False, "error": f"Schematic not found: {schematic_path}"}

    lib_id = f"custom:{part_name}"

    # Resolve pins from known parts or caller-supplied
    known = _KNOWN_PARTS.get(part_name)
    if known:
        resolved_pins = known["pins"]
        if not description:
            description = known.get("description", part_name)
        ref_prefix = known.get("ref_prefix", ref_prefix)
    elif pins:
        resolved_pins = [(p["name"], p["number"], p.get("type", "bidirectional")) for p in pins]
    else:
        return {
            "success": False,
            "error": (
                f"Part '{part_name}' is not a known part and no pins were supplied. "
                f"Provide a 'pins' list or use one of: {', '.join(_KNOWN_PARTS.keys())}"
            ),
        }

    if not description:
        description = f"Custom component: {part_name}"

    # Build symbol definition and component instance
    sym_def = _build_symbol_def(lib_id, description, resolved_pins, ref_prefix)
    instance = _build_component_instance(lib_id, reference, value, x, y, resolved_pins)

    with open(schematic_path) as f:
        content = f.read()

    # Embed symbol in lib_symbols if not already present
    if f'(symbol "{lib_id}"' not in content:
        marker = "\t(lib_symbols\n\t)"
        if marker in content:
            content = content.replace(marker, f"\t(lib_symbols\n{sym_def}\n\t)", 1)
        else:
            # lib_symbols already has content — find the closing of lib_symbols block
            ls_start = content.find("\t(lib_symbols\n")
            if ls_start != -1:
                depth = 0
                for i, ch in enumerate(content[ls_start:]):
                    if ch == "(":
                        depth += 1
                    elif ch == ")":
                        depth -= 1
                        if depth == 0:
                            insert_at = ls_start + i
                            content = content[:insert_at] + f"\n{sym_def}\n\t" + content[insert_at:]
                            break

    # Insert component instance before the final closing paren
    idx = content.rfind(")")
    if idx == -1:
        return {"success": False, "error": "Malformed schematic: no closing paren"}
    content = content[:idx] + instance + "\n" + content[idx:]

    with open(schematic_path, "w") as f:
        f.write(content)

    return {
        "success": True,
        "lib_id": lib_id,
        "reference": reference,
        "value": value,
        "pin_count": len(resolved_pins),
        "description": description,
        "is_known_part": known is not None,
    }


def list_known_virtual_parts() -> dict[str, Any]:
    """List all pre-defined virtual parts available for use without supplying pins.

    Returns:
        Dict with parts list, each entry has name, description, pin_count.
    """
    parts = []
    for name, info in _KNOWN_PARTS.items():
        parts.append(
            {
                "name": name,
                "description": info.get("description", ""),
                "pin_count": len(info["pins"]),
                "ref_prefix": info.get("ref_prefix", "U"),
                "lib_id": f"custom:{name}",
            }
        )
    return {"success": True, "parts": parts, "count": len(parts)}


def register_virtual_component_tools(mcp: FastMCP) -> None:
    """Register virtual component tools with the MCP server."""
    mcp.tool()(create_virtual_component)
    mcp.tool()(list_known_virtual_parts)
    logger.info(
        "Registered virtual component tools: create_virtual_component, list_known_virtual_parts"
    )
