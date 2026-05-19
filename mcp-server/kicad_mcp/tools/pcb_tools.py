"""PCB layout generation tools — create and edit .kicad_pcb files programmatically."""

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

KICAD_CLI = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"
FOOTPRINT_BASE = "/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints"

# Default footprint mappings for common schematic lib_ids
_DEFAULT_FOOTPRINTS: dict[str, str] = {
    # Passive: resistors
    "Device:R": "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal",
    "Device:R_Small": "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal",
    "Device:R_Pack04": "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal",
    "Device:R_Potentiometer": "Potentiometer_THT:Potentiometer_Alpha_RD901F-40-00D_Single_Vertical",
    "Device:RN": "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal",
    # Passive: capacitors
    "Device:C": "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P2.50mm",
    "Device:C_Small": "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P2.50mm",
    "Device:C_Polarized": "Capacitor_THT:CP_Radial_D5.0mm_P2.50mm",
    "Device:C_Polarized_Small": "Capacitor_THT:CP_Radial_D5.0mm_P2.50mm",
    # Passive: inductors & coils
    "Device:L": "Inductor_THT:L_Axial_L5.3mm_D2.2mm_P10.16mm_Horizontal",
    "Device:L_Small": "Inductor_THT:L_Axial_L5.3mm_D2.2mm_P10.16mm_Horizontal",
    # Passive: crystals & oscillators
    "Device:Crystal": "Crystal:Crystal_HC49-4H_Vertical",
    "Device:Crystal_GND24": "Crystal:Crystal_HC49-4H_Vertical",
    # Diodes & LEDs
    "Device:D": "Diode_THT:D_DO-35_SOD27_P7.62mm_Horizontal",
    "Device:D_Zener": "Diode_THT:D_DO-35_SOD27_P7.62mm_Horizontal",
    "Device:D_Schottky": "Diode_THT:D_DO-35_SOD27_P7.62mm_Horizontal",
    "Device:D_Bridge_+AA-": "Diode_THT:D_DO-35_SOD27_P7.62mm_Horizontal",
    "Device:LED": "LED_THT:LED_D3.0mm",
    "Device:LED_RGB": "LED_THT:LED_D5.0mm",
    "Device:LED_RGBW": "LED_THT:LED_D5.0mm",
    # Transistors — BJT
    "Device:NPN": "Package_TO_SOT_THT:TO-92_Inline",
    "Device:PNP": "Package_TO_SOT_THT:TO-92_Inline",
    "Device:Q_NPN_BCE": "Package_TO_SOT_THT:TO-92_Inline",
    "Device:Q_NPN_CBE": "Package_TO_SOT_THT:TO-92_Inline",
    "Device:Q_PNP_BCE": "Package_TO_SOT_THT:TO-92_Inline",
    "Device:Q_PNP_CBE": "Package_TO_SOT_THT:TO-92_Inline",
    "Transistor_BJT:BC547": "Package_TO_SOT_THT:TO-92_Inline",
    "Transistor_BJT:BC557": "Package_TO_SOT_THT:TO-92_Inline",
    "Transistor_BJT:2N2222A": "Package_TO_SOT_THT:TO-92_Inline",
    "Transistor_BJT:2N3904": "Package_TO_SOT_THT:TO-92_Inline",
    "Transistor_BJT:2N3906": "Package_TO_SOT_THT:TO-92_Inline",
    "Transistor_BJT:BC337": "Package_TO_SOT_THT:TO-92_Inline",
    # Transistors — MOSFET
    "Device:Q_NMOS_GSD": "Package_TO_SOT_THT:TO-92_Inline",
    "Device:Q_PMOS_GSD": "Package_TO_SOT_THT:TO-92_Inline",
    "Transistor_FET:2N7000": "Package_TO_SOT_THT:TO-92_Inline",
    "Transistor_FET:BS170": "Package_TO_SOT_THT:TO-92_Inline",
    "Transistor_FET:IRF510": "Package_TO_SOT_THT:TO-220-3_Vertical",
    # Voltage regulators
    "Device:Regulator_Linear": "Package_TO_SOT_THT:TO-220-3_Vertical",
    "Regulator_Linear:LM7805_TO220": "Package_TO_SOT_THT:TO-220-3_Vertical",
    "Regulator_Linear:LM7812_TO220": "Package_TO_SOT_THT:TO-220-3_Vertical",
    "Regulator_Linear:LM317_TO-220": "Package_TO_SOT_THT:TO-220-3_Vertical",
    "Regulator_Linear:L7805": "Package_TO_SOT_THT:TO-220-3_Vertical",
    "Regulator_Linear:L7812": "Package_TO_SOT_THT:TO-220-3_Vertical",
    "Regulator_Linear:LD1117": "Package_TO_SOT_THT:TO-92_Inline",
    "Regulator_Linear:AMS1117-3.3": "Package_TO_SOT_THT:TO-92_Inline",
    # ICs — generic DIP packages
    "Device:IC": "Package_DIP:DIP-8_W7.62mm",
    "Device:MCU": "Package_DIP:DIP-28_W15.24mm",
    # Op-amps
    "Amplifier_Operational:LM358": "Package_DIP:DIP-8_W7.62mm",
    "Amplifier_Operational:LM741": "Package_DIP:DIP-8_W7.62mm",
    "Amplifier_Operational:TL071": "Package_DIP:DIP-8_W7.62mm",
    "Amplifier_Operational:TL072": "Package_DIP:DIP-8_W7.62mm",
    "Amplifier_Operational:NE5532": "Package_DIP:DIP-8_W7.62mm",
    # Logic ICs
    "74xx:74LS00": "Package_DIP:DIP-14_W7.62mm",
    "74xx:74LS04": "Package_DIP:DIP-14_W7.62mm",
    "74xx:74HC00": "Package_DIP:DIP-14_W7.62mm",
    "74xx:74HC04": "Package_DIP:DIP-14_W7.62mm",
    "74xx:74HC595": "Package_DIP:DIP-16_W7.62mm",
    "74xx:74HC165": "Package_DIP:DIP-16_W7.62mm",
    # Timers
    "Device:NE555": "Package_DIP:DIP-8_W7.62mm",
    "Timer:NE555": "Package_DIP:DIP-8_W7.62mm",
    "Timer:LM555": "Package_DIP:DIP-8_W7.62mm",
    # Switches
    "Device:SW_Push": "Button_Switch_THT:SW_PUSH_6mm",
    "Device:SW_SPST": "Button_Switch_THT:SW_DIP_SPSTx01_Slide_9.78x4.72mm_W7.62mm_P2.54mm",
    "Device:SW_SPDT": "Button_Switch_THT:SW_DIP_SPSTx01_Slide_9.78x4.72mm_W7.62mm_P2.54mm",
    "Switch:SW_SPST": "Button_Switch_THT:SW_DIP_SPSTx01_Slide_9.78x4.72mm_W7.62mm_P2.54mm",
    "Switch:SW_SPDT": "Button_Switch_THT:SW_DIP_SPSTx01_Slide_9.78x4.72mm_W7.62mm_P2.54mm",
    "Switch:SW_DPDT": "Button_Switch_THT:SW_DIP_SPSTx02_Slide_9.78x6.64mm_W7.62mm_P2.54mm",
    "Switch:SW_DPST": "Button_Switch_THT:SW_DIP_SPSTx02_Slide_9.78x6.64mm_W7.62mm_P2.54mm",
    # Batteries
    "Device:Battery": "Battery:BatteryHolder_Keystone_1042_1x18650",
    "Device:Battery_Cell": "Battery:BatteryHolder_Keystone_1057_1x2032",
    "Device:BatteryHolder": "Battery:BatteryHolder_Keystone_1057_1x2032",
    # Connectors
    "Connector:Conn_01x02_Pin": "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
    "Connector:Conn_01x03_Pin": "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical",
    "Connector:Conn_01x04_Pin": "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical",
    "Connector:Conn_01x06_Pin": "Connector_PinHeader_2.54mm:PinHeader_1x06_P2.54mm_Vertical",
    "Connector:Conn_01x08_Pin": "Connector_PinHeader_2.54mm:PinHeader_1x08_P2.54mm_Vertical",
    "Connector:Conn_02x03_Odd_Even": "Connector_PinHeader_2.54mm:PinHeader_2x03_P2.54mm_Vertical",
    "Connector:USB_B_Mini": "Connector_USB:USB_Mini-B_Wuerth_614_105_150_42",
    "Connector:Barrel_Jack": "Connector_BarrelJack:BarrelJack_Wuerth_694106301002_Horizontal",
}

_BLANK_PCB = (
    "(kicad_pcb\n"
    "\t(version 20241229)\n"
    '\t(generator "kicad_agentic_studio")\n'
    '\t(generator_version "1.0")\n'
    "\t(general\n"
    "\t\t(thickness 1.6)\n"
    "\t\t(legacy_teardrops no)\n"
    "\t)\n"
    '\t(paper "A4")\n'
    "\t(layers\n"
    '\t\t(0 "F.Cu" signal)\n'
    '\t\t(2 "B.Cu" signal)\n'
    '\t\t(5 "F.SilkS" user "F.Silkscreen")\n'
    '\t\t(7 "B.SilkS" user "B.Silkscreen")\n'
    '\t\t(1 "F.Mask" user)\n'
    '\t\t(3 "B.Mask" user)\n'
    '\t\t(25 "Edge.Cuts" user)\n'
    '\t\t(31 "F.CrtYd" user "F.Courtyard")\n'
    '\t\t(29 "B.CrtYd" user "B.Courtyard")\n'
    '\t\t(35 "F.Fab" user)\n'
    '\t\t(33 "B.Fab" user)\n'
    "\t)\n"
    "\t(setup\n"
    "\t\t(pad_to_mask_clearance 0)\n"
    "\t\t(allow_soldermask_bridges_in_footprints no)\n"
    "\t\t(pcbplotparams\n"
    "\t\t\t(layerselection 0x00010fc_ffffffff)\n"
    "\t\t\t(plot_on_all_layers_selection 0x0000000_00000000)\n"
    "\t\t\t(disableapertmacros no)\n"
    "\t\t\t(usegerberextensions no)\n"
    "\t\t\t(usegerberattributes yes)\n"
    "\t\t\t(usegerberadvancedattributes yes)\n"
    "\t\t\t(creategerberjobfile yes)\n"
    "\t\t\t(dashed_line_dash_ratio 12.000000)\n"
    "\t\t\t(dashed_line_gap_ratio 3.000000)\n"
    "\t\t\t(svgprecision 4)\n"
    "\t\t\t(plotframeref no)\n"
    "\t\t\t(viasonmask no)\n"
    "\t\t\t(mode 1)\n"
    "\t\t\t(useauxorigin no)\n"
    "\t\t\t(hpglpennumber 1)\n"
    "\t\t\t(hpglpenspeed 20)\n"
    "\t\t\t(hpglpendiameter 15.000000)\n"
    "\t\t\t(pdf_front_fp_property_popups yes)\n"
    "\t\t\t(pdf_back_fp_property_popups yes)\n"
    "\t\t\t(dxfpolygonmode yes)\n"
    "\t\t\t(dxfimperialunits yes)\n"
    "\t\t\t(dxfusepcbnewfont yes)\n"
    "\t\t\t(psnegative no)\n"
    "\t\t\t(psa4output no)\n"
    "\t\t\t(plotreference yes)\n"
    "\t\t\t(plotvalue yes)\n"
    "\t\t\t(plotfptext yes)\n"
    "\t\t\t(plotinvisibletext no)\n"
    "\t\t\t(sketchpadsonfab no)\n"
    "\t\t\t(subtractmaskfromsilk no)\n"
    "\t\t\t(outputformat 1)\n"
    "\t\t\t(mirror no)\n"
    "\t\t\t(drillshape 1)\n"
    "\t\t\t(scaleselection 1)\n"
    '\t\t\t(outputdirectory "")\n'
    "\t\t)\n"
    "\t)\n"
    '\t(net 0 "")\n'
    "{nets}"
    "{footprints}"
    "{board_outline}"
    ")\n"
)


def _read_pcb(pcb_path: str) -> str:
    with open(pcb_path) as f:
        return f.read()


def _write_pcb(pcb_path: str, content: str) -> None:
    with open(pcb_path, "w") as f:
        f.write(content)


def _insert_before_closing(content: str, element: str) -> str:
    idx = content.rfind(")")
    if idx == -1:
        return content + "\n" + element
    return content[:idx] + element + "\n" + content[idx:]


def _extract_footprint_def(lib_name: str, fp_name: str) -> str | None:
    """Read a footprint definition from the KiCad footprint library."""
    fp_path = os.path.join(FOOTPRINT_BASE, f"{lib_name}.pretty", f"{fp_name}.kicad_mod")
    if not os.path.exists(fp_path):
        return None
    with open(fp_path) as f:
        return f.read()


def _place_footprint(
    fp_def: str,
    footprint_id: str,
    reference: str,
    value: str,
    x: float,
    y: float,
) -> str:
    """Take a raw .kicad_mod file content and produce a placed footprint block.

    Injects position, reference, value, and new UUIDs so kicad-cli can render it.
    """
    # Strip the outer (footprint ...) wrapper — we'll rebuild it with position
    # The .kicad_mod starts with (footprint "lib:name" (version ...) ...
    # We need to: change the header, inject (at x y), replace Reference/Value, add UUIDs

    lines = fp_def.splitlines()

    # Replace first line: (footprint "old_name" ... -> (footprint "lib:name"
    lines[0] = f'\t(footprint "{footprint_id}"'

    # Remove any existing top-level (layer ...) and (at ...) lines from the raw
    # .kicad_mod content — the library footprint already contains these but they
    # must appear in the right position after version/generator lines.
    # Keeping them causes duplicates that break kicad-cli ("Failed to load board").
    cleaned = []
    for line in lines[1:]:
        stripped = line.strip()
        if re.match(r'^\(layer\s+"[^"]+"', stripped) or re.match(r'^\(at\s+', stripped):
            continue
        cleaned.append(line)
    lines = [lines[0]] + cleaned

    # Inject (at x y), (layer "F.Cu"), (uuid ...) after version/generator lines
    header_inject = [
        '\t\t(layer "F.Cu")',
        f'\t\t(uuid "{uuid.uuid4()}")',
        f"\t\t(at {x:.3f} {y:.3f})",
    ]

    insert_idx = 1
    for i, line in enumerate(lines[1:], 1):
        stripped = line.strip()
        if stripped.startswith("(version") or stripped.startswith("(generator"):
            insert_idx = i + 1
        else:
            break

    for j, h in enumerate(header_inject):
        lines.insert(insert_idx + j, h)

    result = "\n".join(lines)

    # Replace Reference property value
    result = re.sub(
        r'(\(property "Reference" ")[^"]*(")',
        rf"\g<1>{reference}\g<2>",
        result,
        count=1,
    )
    # Replace Value property value
    result = re.sub(
        r'(\(property "Value" ")[^"]*(")',
        rf"\g<1>{value}\g<2>",
        result,
        count=1,
    )
    # Replace all (uuid "...") with fresh UUIDs
    result = re.sub(r'\(uuid "[^"]*"\)', lambda _: f'(uuid "{uuid.uuid4()}")', result)

    return result


def _get_nets_from_schematic(sch_path: str) -> list[str]:
    """Extract net names from a schematic file (power symbols + net labels)."""
    if not os.path.exists(sch_path):
        return []
    with open(sch_path) as f:
        content = f.read()
    # Find power net names from Value properties of power symbols
    nets = set()
    for m in re.finditer(r'\(property "Value" "([^"]+)"', content):
        val = m.group(1)
        if val in ("VCC", "GND", "VDD", "+5V", "+3V3", "+3.3V", "+12V", "-12V"):
            nets.add(val)
    # Find net labels
    for m in re.finditer(r'\(label "([^"]+)"', content):
        nets.add(m.group(1))
    return sorted(nets)


def _fallback_footprint(lib_id: str) -> str:
    """Best-effort footprint for unknown lib_ids based on name patterns."""
    name = lib_id.lower()
    if "switch" in name or "sw_" in name:
        return "Button_Switch_THT:SW_DIP_SPSTx01_Slide_9.78x4.72mm_W7.62mm_P2.54mm"
    if "battery" in name or "cell" in name:
        return "Battery:BatteryHolder_Keystone_1057_1x2032"
    if "led" in name:
        return "LED_THT:LED_D3.0mm"
    if "diode" in name or ":d_" in name or lib_id.endswith(":D"):
        return "Diode_THT:D_DO-35_SOD27_P7.62mm_Horizontal"
    if "resistor" in name or lib_id.endswith(":R") or ":r_" in name:
        return "Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal"
    if "capacitor" in name or lib_id.endswith(":C") or ":c_" in name:
        return "Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P2.50mm"
    if "transistor" in name or "npn" in name or "pnp" in name or "mosfet" in name or ":q_" in name:
        return "Package_TO_SOT_THT:TO-92_Inline"
    if "regulator" in name or "lm78" in name or "lm79" in name or "ldo" in name:
        return "Package_TO_SOT_THT:TO-220-3_Vertical"
    if "crystal" in name or "xtal" in name:
        return "Crystal:Crystal_HC49-4H_Vertical"
    if "inductor" in name or lib_id.endswith(":L"):
        return "Inductor_THT:L_Axial_L5.3mm_D2.2mm_P10.16mm_Horizontal"
    if "connector" in name or "conn_" in name or "header" in name:
        return "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical"
    if "dip" in name or "555" in name or "ic" in name:
        return "Package_DIP:DIP-8_W7.62mm"
    return ""


# ---------------------------------------------------------------------------
# Tool implementations
# ---------------------------------------------------------------------------


def create_pcb(
    project_path: str,
    components: list[dict[str, Any]],
    board_width_mm: float = 50.0,
    board_height_mm: float = 40.0,
) -> dict[str, Any]:
    """Create a PCB layout file from a list of components.

    Args:
        project_path: Path to the KiCad project directory.
        components: List of dicts with keys: reference, lib_id, value, footprint (optional).
                    Example: [{"reference": "R1", "lib_id": "Device:R", "value": "330"}]
        board_width_mm: Board width in millimeters.
        board_height_mm: Board height in millimeters.
    """
    if not os.path.exists(project_path):
        return {"success": False, "error": f"Project path not found: {project_path}"}

    project_name = os.path.basename(project_path)
    pcb_path = os.path.join(project_path, f"{project_name}.kicad_pcb")

    # Build net list
    sch_path = os.path.join(project_path, f"{project_name}.kicad_sch")
    nets = _get_nets_from_schematic(sch_path)
    net_lines = ""
    for i, net in enumerate(nets, start=1):
        net_lines += f'\t(net {i} "{net}")\n'

    # Place components in a grid, left to right
    footprint_lines = ""
    x_start, y_center = 20.0, 20.0
    x_step = 25.0  # generous spacing — handles large footprints like coin cell holders
    skipped: list[str] = []

    # Auto-size board to fit all components with margin
    placed_count_est = sum(
        1
        for c in components
        if (
            c.get("footprint")
            or _DEFAULT_FOOTPRINTS.get(c.get("lib_id", ""), "")
            or _fallback_footprint(c.get("lib_id", ""))
        )
    )
    min_board_w = x_start + max(placed_count_est, 1) * x_step + x_start
    min_board_h = 45.0
    board_width_mm = max(board_width_mm, min_board_w)
    board_height_mm = max(board_height_mm, min_board_h)

    x, y = x_start, y_center

    for comp in components:
        ref = comp.get("reference", "U1")
        lib_id = comp.get("lib_id", "Device:R")
        value = comp.get("value", "?")
        footprint = comp.get("footprint") or _DEFAULT_FOOTPRINTS.get(lib_id, "")

        # Fallback: try prefix-based matching (e.g. "Switch:SW_..." → SPST footprint)
        if not footprint:
            footprint = _fallback_footprint(lib_id)

        if not footprint:
            logger.warning(f"No footprint for {lib_id}, skipping {ref}")
            skipped.append(f"{ref} ({lib_id})")
            continue

        parts = footprint.split(":", 1)
        if len(parts) != 2:
            skipped.append(f"{ref} (bad footprint id: {footprint})")
            continue
        fp_lib, fp_name = parts

        fp_def = _extract_footprint_def(fp_lib, fp_name)
        if not fp_def:
            logger.warning(f"Footprint not found: {footprint}")
            skipped.append(f"{ref} (footprint file missing: {footprint})")
            continue

        # Embed the real footprint content, injecting position, reference, value, uuid
        placed = _place_footprint(fp_def, footprint, ref, value, x, y)
        footprint_lines += placed + "\n"
        x += x_step

    # Board outline (Edge.Cuts rectangle)
    board_outline = (
        f"\t(gr_rect\n"
        f"\t\t(start 0 0)\n"
        f"\t\t(end {board_width_mm} {board_height_mm})\n"
        f"\t\t(stroke\n"
        f"\t\t\t(width 0.05)\n"
        f"\t\t\t(type solid)\n"
        f"\t\t)\n"
        f'\t\t(layer "Edge.Cuts")\n'
        f'\t\t(uuid "{uuid.uuid4()}")\n'
        f"\t)\n"
    )

    content = (
        _BLANK_PCB.replace("{nets}", net_lines)
        .replace("{footprints}", footprint_lines)
        .replace("{board_outline}", board_outline)
    )

    _write_pcb(pcb_path, content)
    placed_count = len(components) - len(skipped)
    logger.info(f"Created PCB: {pcb_path} ({placed_count} placed, {len(skipped)} skipped)")

    result: dict[str, Any] = {
        "success": True,
        "pcb_path": pcb_path,
        "components_placed": placed_count,
        "board_size_mm": f"{board_width_mm}x{board_height_mm}",
    }
    if skipped:
        result["skipped_components"] = skipped
        result["warning"] = (
            f"{len(skipped)} component(s) were skipped because no footprint could be found: "
            + ", ".join(skipped)
            + ". Pass 'footprint' explicitly in the components list for these."
        )
    return result


def render_pcb_3d(
    pcb_path: str,
    output_path: str | None = None,
    side: str = "top",
    quality: str = "high",
    width: int = 1920,
    height: int = 1080,
    rotate: str = "-45,0,45",
) -> dict[str, Any]:
    """Render a 3D image of the PCB using kicad-cli.

    Args:
        pcb_path: Full path to the .kicad_pcb file.
        output_path: Output PNG path. Defaults to same dir as PCB.
        side: View side — top, bottom, left, right, front, back.
        quality: Render quality — basic or high.
        width: Image width in pixels.
        height: Image height in pixels.
        rotate: Board rotation as 'X,Y,Z' degrees e.g. '-45,0,45' for isometric.
    """
    if not os.path.exists(pcb_path):
        return {"success": False, "error": f"PCB not found: {pcb_path}"}

    cli = _cli_manager.find_kicad_cli() or KICAD_CLI
    if not os.path.exists(cli):
        return {"success": False, "error": "kicad-cli not found"}

    if not output_path:
        base = os.path.splitext(pcb_path)[0]
        output_path = f"{base}_3d_{side}.png"

    cmd = [
        cli,
        "pcb",
        "render",
        "--output",
        output_path,
        "--side",
        side,
        "--quality",
        quality,
        "--width",
        str(width),
        "--height",
        str(height),
        "--background",
        "opaque",
        "--floor",
        "--perspective",
    ]
    if rotate:
        cmd += ["--rotate", rotate]
    cmd.append(pcb_path)

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return {"success": False, "error": "3D render timed out"}
    except Exception as e:
        return {"success": False, "error": str(e)}

    if result.returncode != 0:
        return {
            "success": False,
            "error": result.stderr or "kicad-cli render failed",
            "return_code": result.returncode,
        }

    return {
        "success": True,
        "output_path": output_path,
        "side": side,
        "size": f"{width}x{height}",
    }


def export_pcb_step(pcb_path: str, output_path: str | None = None) -> dict[str, Any]:
    """Export the PCB as a STEP 3D model file.

    Args:
        pcb_path: Full path to the .kicad_pcb file.
        output_path: Output .step path. Defaults to same dir as PCB.
    """
    if not os.path.exists(pcb_path):
        return {"success": False, "error": f"PCB not found: {pcb_path}"}

    cli = _cli_manager.find_kicad_cli() or KICAD_CLI
    if not os.path.exists(cli):
        return {"success": False, "error": "kicad-cli not found"}

    if not output_path:
        output_path = os.path.splitext(pcb_path)[0] + ".step"

    cmd = [cli, "pcb", "export", "step", "--output", output_path, pcb_path]

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired:
        return {"success": False, "error": "STEP export timed out"}
    except Exception as e:
        return {"success": False, "error": str(e)}

    return {
        "success": result.returncode == 0,
        "output_path": output_path if os.path.exists(output_path) else None,
        "return_code": result.returncode,
        "stderr": result.stderr,
    }


def run_drc(pcb_path: str) -> dict[str, Any]:
    """Run Design Rules Check on a PCB via kicad-cli.

    Args:
        pcb_path: Full path to the .kicad_pcb file.
    """
    if not os.path.exists(pcb_path):
        return {"success": False, "error": f"PCB not found: {pcb_path}"}

    cli = _cli_manager.find_kicad_cli() or KICAD_CLI
    if not os.path.exists(cli):
        return {"success": False, "error": "kicad-cli not found"}

    report_path = os.path.join(os.path.dirname(pcb_path), "drc_report.json")

    try:
        result = subprocess.run(
            [cli, "pcb", "drc", "--format", "json", "--output", report_path, pcb_path],
            capture_output=True,
            text=True,
            timeout=60,
        )
    except subprocess.TimeoutExpired:
        return {"success": False, "error": "DRC timed out"}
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
    }


def read_pcb(pcb_path: str) -> dict[str, Any]:
    """Read a .kicad_pcb file and return structured data about placed components.

    Returns component inventory with positions, footprints, and board dimensions.
    Use this to inspect an existing PCB and cross-check against the schematic.

    Args:
        pcb_path: Full path to the .kicad_pcb file.
    """
    pcb_path = os.path.expanduser(pcb_path)
    if not os.path.exists(pcb_path):
        return {"success": False, "error": f"PCB not found: {pcb_path}"}

    content = _read_pcb(pcb_path)

    # Patterns to extract footprint header and properties
    fp_header_pattern = re.compile(r'\(footprint\s+"([^"]+)"', re.DOTALL)
    at_pattern = re.compile(r"\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+([-\d.]+))?\)")
    ref_pattern = re.compile(r'\(property\s+"Reference"\s+"([^"]+)"')
    val_pattern = re.compile(r'\(property\s+"Value"\s+"([^"]+)"')

    components = []
    pos = 0
    while True:
        m = fp_header_pattern.search(content, pos)
        if not m:
            break
        fp_id = m.group(1)
        block_start = m.start()

        # Extract the full footprint block by tracking paren depth
        depth = 0
        block_end = block_start
        for i, ch in enumerate(content[block_start:]):
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    block_end = block_start + i + 1
                    break
        if block_end <= block_start:
            pos = m.end()
            continue

        block = content[block_start:block_end]

        # Find the (at X Y [ANGLE]) — the first one after the footprint header is the placement
        at_m = at_pattern.search(block)
        ref_m = ref_pattern.search(block)
        val_m = val_pattern.search(block)

        x = float(at_m.group(1)) if at_m else 0.0
        y = float(at_m.group(2)) if at_m else 0.0
        angle = float(at_m.group(3)) if (at_m and at_m.group(3)) else 0.0
        ref = ref_m.group(1) if ref_m else "?"
        value = val_m.group(1) if val_m else "?"

        components.append(
            {
                "reference": ref,
                "footprint": fp_id,
                "value": value,
                "x": x,
                "y": y,
                "angle": angle,
            }
        )
        pos = block_end

    # Parse board outline from gr_rect on Edge.Cuts
    board_width = 0.0
    board_height = 0.0
    outline_m = re.search(
        r"\(gr_rect\s*\(start\s+([-\d.]+)\s+([-\d.]+)\)\s*\(end\s+([-\d.]+)\s+([-\d.]+)\)",
        content,
    )
    if outline_m:
        x1, y1 = float(outline_m.group(1)), float(outline_m.group(2))
        x2, y2 = float(outline_m.group(3)), float(outline_m.group(4))
        board_width = abs(x2 - x1)
        board_height = abs(y2 - y1)

    return {
        "success": True,
        "pcb_path": pcb_path,
        "board_size_mm": f"{board_width}x{board_height}",
        "component_count": len(components),
        "components": components,
    }


def validate_design(project_path: str) -> dict[str, Any]:
    """Validate a KiCad project — cross-checks schematic vs PCB and runs ERC + DRC.

    Returns a single unified list of all problems with severity levels.
    Call this after completing any design work to catch issues proactively.

    Args:
        project_path: Path to the KiCad project directory.
    """
    project_path = os.path.expanduser(project_path)
    project_name = os.path.basename(project_path.rstrip("/"))
    sch_path = os.path.join(project_path, f"{project_name}.kicad_sch")
    pcb_path = os.path.join(project_path, f"{project_name}.kicad_pcb")

    problems: list[dict[str, Any]] = []
    sch_refs: set[str] = set()
    pcb_refs: set[str] = set()
    erc_violations = 0
    drc_violations = 0

    # --- Schematic ---
    if not os.path.exists(sch_path):
        problems.append(
            {
                "severity": "error",
                "type": "missing_file",
                "message": f"Schematic not found: {sch_path}",
            }
        )
    else:
        with open(sch_path) as f:
            sch_content = f.read()
        # Collect non-power component references
        for ref in re.findall(r'\(property "Reference" "([^#"][^"]*)"', sch_content):
            sch_refs.add(ref)

        # Run ERC via kicad-cli
        cli = _cli_manager.find_kicad_cli() or KICAD_CLI
        if os.path.exists(cli):
            erc_report_path = os.path.join(project_path, "erc_report.json")
            try:
                subprocess.run(
                    [cli, "sch", "erc", "--format", "json", "--output", erc_report_path, sch_path],
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
                if os.path.exists(erc_report_path):
                    with open(erc_report_path) as f:
                        erc_data = json.load(f)
                    for v in erc_data.get("violations", []):
                        erc_violations += 1
                        sev = v.get("severity", "warning").lower()
                        desc = v.get("description", "ERC violation")
                        problems.append(
                            {
                                "severity": sev,
                                "type": "erc",
                                "message": desc,
                            }
                        )
            except Exception as e:
                logger.warning(f"ERC failed: {e}")

    # --- PCB ---
    if not os.path.exists(pcb_path):
        problems.append(
            {
                "severity": "error",
                "type": "missing_file",
                "message": f"PCB not found: {pcb_path}",
            }
        )
    else:
        pcb_data = read_pcb(pcb_path)
        if pcb_data.get("success"):
            for comp in pcb_data.get("components", []):
                ref = comp.get("reference", "?")
                if ref and ref != "?":
                    pcb_refs.add(ref)

        # Run DRC
        drc_result = run_drc(pcb_path)
        if drc_result.get("success"):
            for v in drc_result.get("violations", []):
                drc_violations += 1
                sev = v.get("severity", "warning").lower()
                desc = v.get("description", "DRC violation")
                problems.append(
                    {
                        "severity": sev,
                        "type": "drc",
                        "message": desc,
                    }
                )

    # --- Cross-check ---
    missing_from_pcb = sorted(sch_refs - pcb_refs)
    extra_in_pcb = sorted(pcb_refs - sch_refs)

    for ref in missing_from_pcb:
        problems.append(
            {
                "severity": "error",
                "type": "missing_from_pcb",
                "message": f"{ref} is in schematic but not placed in PCB",
            }
        )

    for ref in extra_in_pcb:
        problems.append(
            {
                "severity": "warning",
                "type": "extra_in_pcb",
                "message": f"{ref} is in PCB but not found in schematic",
            }
        )

    error_count = sum(1 for p in problems if p["severity"] == "error")
    warning_count = sum(1 for p in problems if p["severity"] == "warning")

    if error_count > 0:
        status = "errors"
    elif warning_count > 0:
        status = "warnings"
    else:
        status = "ok"

    return {
        "success": True,
        "project_path": project_path,
        "problems": problems,
        "summary": {
            "errors": error_count,
            "warnings": warning_count,
            "schematic_components": len(sch_refs),
            "pcb_components": len(pcb_refs),
            "missing_from_pcb": missing_from_pcb,
            "erc_violations": erc_violations,
            "drc_violations": drc_violations,
        },
        "status": status,
    }


def add_footprint_to_pcb(
    pcb_path: str,
    reference: str,
    lib_id: str,
    value: str,
    footprint: str = "",
    x: float = 0.0,
    y: float = 0.0,
) -> dict[str, Any]:
    """Add a missing component footprint to an existing PCB layout.

    Use this when validate_design reports a component is missing from the PCB.
    Pass the footprint string explicitly, or leave empty to auto-select.

    Args:
        pcb_path: Full path to the .kicad_pcb file.
        reference: Reference designator, e.g. "SW1".
        lib_id: Schematic lib_id, e.g. "Switch:SW_SPST".
        value: Component value, e.g. "SW_SPST".
        footprint: Footprint string "lib:name". Auto-selected if empty.
        x: X position in mm. Auto-placed if 0.
        y: Y position in mm. Auto-placed if 0.
    """
    pcb_path = os.path.expanduser(pcb_path)
    if not os.path.exists(pcb_path):
        return {"success": False, "error": f"PCB not found: {pcb_path}"}

    # Guard: refuse to add a duplicate reference
    existing = read_pcb(pcb_path)
    if existing.get("success"):
        existing_refs = {c["reference"] for c in existing.get("components", [])}
        if reference in existing_refs:
            return {
                "success": False,
                "error": f"{reference} already exists in the PCB. Use update_footprint to change its footprint, or call create_pcb to rebuild the whole layout.",
            }

    # Resolve footprint
    if not footprint:
        footprint = _DEFAULT_FOOTPRINTS.get(lib_id, "") or _fallback_footprint(lib_id)
    if not footprint:
        return {
            "success": False,
            "error": f"No footprint found for lib_id '{lib_id}'. Pass footprint explicitly.",
        }

    # Auto-place: find rightmost component and place to its right
    if x == 0.0 and y == 0.0:
        pcb_data = read_pcb(pcb_path)
        if pcb_data.get("success") and pcb_data.get("components"):
            max_x = max(c["x"] for c in pcb_data["components"])
            x = max_x + 15.0
            y = 20.0
        else:
            x, y = 20.0, 20.0

    parts = footprint.split(":", 1)
    if len(parts) != 2:
        return {
            "success": False,
            "error": f"Invalid footprint format (expected 'lib:name'): {footprint}",
        }
    fp_lib, fp_name = parts

    fp_def = _extract_footprint_def(fp_lib, fp_name)
    if not fp_def:
        return {"success": False, "error": f"Footprint file not found: {footprint}"}

    placed = _place_footprint(fp_def, footprint, reference, value, x, y)
    content = _read_pcb(pcb_path)
    content = _insert_before_closing(content, placed)
    _write_pcb(pcb_path, content)

    logger.info(f"Added footprint {reference} ({footprint}) to {pcb_path}")
    return {
        "success": True,
        "pcb_path": pcb_path,
        "reference": reference,
        "footprint": footprint,
        "x": x,
        "y": y,
    }


def update_footprint(
    pcb_path: str,
    reference: str,
    new_footprint: str,
) -> dict[str, Any]:
    """Replace the footprint of a component already placed in the PCB.

    Use this when a component has the wrong package size, missing 3D model,
    or incorrect pinout. The component keeps its current position.

    Args:
        pcb_path: Full path to the .kicad_pcb file.
        reference: Reference designator of the component to update, e.g. "R1".
        new_footprint: New footprint string "lib:name".
    """
    pcb_path = os.path.expanduser(pcb_path)
    if not os.path.exists(pcb_path):
        return {"success": False, "error": f"PCB not found: {pcb_path}"}

    content = _read_pcb(pcb_path)

    # Find all footprint blocks and locate the one with the matching reference
    fp_header_pattern = re.compile(r'\(footprint\s+"([^"]+)"')
    ref_search = f'(property "Reference" "{reference}"'

    block_start = -1
    block_end = -1
    old_fp = ""

    pos = 0
    while True:
        m = fp_header_pattern.search(content, pos)
        if not m:
            break
        candidate_start = m.start()
        # Extract the full block
        depth = 0
        candidate_end = candidate_start
        for i, ch in enumerate(content[candidate_start:]):
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    candidate_end = candidate_start + i + 1
                    break
        if candidate_end <= candidate_start:
            pos = m.end()
            continue

        block = content[candidate_start:candidate_end]
        if ref_search in block:
            block_start = candidate_start
            block_end = candidate_end
            old_fp = m.group(1)
            break

        pos = candidate_end

    if block_start == -1:
        return {"success": False, "error": f"Component '{reference}' not found in PCB"}

    old_block = content[block_start:block_end]

    # Extract position and value from old block
    at_m = re.search(r"\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+([-\d.]+))?\)", old_block)
    val_m = re.search(r'\(property\s+"Value"\s+"([^"]+)"', old_block)

    x = float(at_m.group(1)) if at_m else 0.0
    y = float(at_m.group(2)) if at_m else 0.0
    value = val_m.group(1) if val_m else reference

    # Build new footprint block
    parts = new_footprint.split(":", 1)
    if len(parts) != 2:
        return {
            "success": False,
            "error": f"Invalid footprint format (expected 'lib:name'): {new_footprint}",
        }
    fp_lib, fp_name = parts

    fp_def = _extract_footprint_def(fp_lib, fp_name)
    if not fp_def:
        return {"success": False, "error": f"Footprint file not found: {new_footprint}"}

    new_block = _place_footprint(fp_def, new_footprint, reference, value, x, y)

    # Replace old block with new block
    content = content[:block_start] + new_block + content[block_end:]
    _write_pcb(pcb_path, content)

    logger.info(f"Updated footprint for {reference}: {old_fp} -> {new_footprint}")
    return {
        "success": True,
        "pcb_path": pcb_path,
        "reference": reference,
        "old_footprint": old_fp,
        "new_footprint": new_footprint,
    }


def ensure_3d_render(
    project_path: str,
    side: str = "top",
) -> dict[str, Any]:
    """Ensure a 3D render exists for the project — renders only if missing or stale.

    Checks if the PNG render is newer than the PCB file. If not, re-renders.
    Use this instead of render_pcb_3d when you want smart caching.

    Args:
        project_path: Path to the KiCad project directory.
        side: "top" or "bottom".
    """
    project_path = os.path.expanduser(project_path)
    project_name = os.path.basename(project_path.rstrip("/"))
    pcb_path = os.path.join(project_path, f"{project_name}.kicad_pcb")
    render_path = os.path.join(project_path, f"pcb_3d_{side}.png")

    if not os.path.exists(pcb_path):
        return {"success": False, "error": f"PCB not found: {pcb_path}"}

    # Return cached render if it's newer than the PCB
    if os.path.exists(render_path) and os.path.getmtime(render_path) >= os.path.getmtime(pcb_path):
        logger.info(f"3D render is up to date: {render_path}")
        return {
            "success": True,
            "output_path": render_path,
            "side": side,
            "cached": True,
        }

    # Re-render
    result = render_pcb_3d(pcb_path, output_path=render_path, side=side)
    result["output_path"] = render_path
    result["cached"] = False
    return result


# ---------------------------------------------------------------------------
# MCP registration
# ---------------------------------------------------------------------------


def register_pcb_tools(mcp: FastMCP) -> None:
    """Register PCB layout and 3D tools with the MCP server."""
    mcp.tool()(create_pcb)
    mcp.tool()(read_pcb)
    mcp.tool()(validate_design)
    mcp.tool()(add_footprint_to_pcb)
    mcp.tool()(update_footprint)
    mcp.tool()(ensure_3d_render)
    mcp.tool()(render_pcb_3d)
    mcp.tool()(export_pcb_step)
    mcp.tool()(run_drc)
