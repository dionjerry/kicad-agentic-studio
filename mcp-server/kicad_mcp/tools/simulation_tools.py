"""Simulation tools — convert .kicad_sch to SPICE netlist and run ngspice."""

import logging
import os
import re
import shutil
import subprocess
import tempfile
from typing import Any

from fastmcp import FastMCP

logger = logging.getLogger(__name__)

# SPICE model library for common passives and semiconductors
_SPICE_MODELS: dict[str, str] = {
    "Device:R": ".model {ref} R",
    "Device:C": ".model {ref} C",
    "Device:L": ".model {ref} L",
    "Device:D": ".model DLED D(Is=2.52e-9 Rs=0.5 N=1.752 Cjo=4p M=.4 tt=20n)",
    "Device:LED": ".model DLED D(Is=2.52e-9 Rs=0.5 N=1.752 Cjo=4p M=.4 tt=20n)",
    "Device:Battery": None,
}

# Map lib_id to SPICE element prefix
_SPICE_PREFIX: dict[str, str] = {
    "Device:R": "R",
    "Device:C": "C",
    "Device:L": "L",
    "Device:D": "D",
    "Device:LED": "D",
    "Device:Battery": "V",
    "power:VCC": None,  # handled as voltage source
    "power:GND": None,  # handled as ground reference
}

# Analysis type constants
ANALYSIS_OP = "op"
ANALYSIS_DC = "dc"
ANALYSIS_TRAN = "tran"
ANALYSIS_AC = "ac"


def _find_ngspice() -> str | None:
    """Find the ngspice executable."""
    # Check PATH first
    found = shutil.which("ngspice")
    if found:
        return found
    # Common install locations
    for path in [
        "/usr/local/bin/ngspice",
        "/opt/homebrew/bin/ngspice",
        "/usr/bin/ngspice",
    ]:
        if os.path.exists(path):
            return path
    return None


def _parse_schematic_components(sch_path: str) -> list[dict[str, Any]]:
    """Parse component instances from a .kicad_sch file."""
    with open(sch_path) as f:
        content = f.read()

    components = []
    # Match symbol blocks: (symbol (lib_id "...") ... (property "Reference" "...") ...)
    for m in re.finditer(r"\(symbol\s*\(lib_id", content):
        start = m.start()
        # Find the full block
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

        lib_id_m = re.search(r'\(lib_id\s*"([^"]+)"\)', block)
        ref_m = re.search(r'\(property\s+"Reference"\s+"([^"]+)"', block)
        val_m = re.search(r'\(property\s+"Value"\s+"([^"]+)"', block)

        if lib_id_m and ref_m and val_m:
            ref = ref_m.group(1)
            # Skip power symbols and empty references
            if not ref.startswith("#") and ref != "~":
                components.append(
                    {
                        "lib_id": lib_id_m.group(1),
                        "reference": ref,
                        "value": val_m.group(1),
                    }
                )

    return components


def _parse_net_labels(sch_path: str) -> dict[str, str]:
    """Parse net labels from schematic (maps label name to net)."""
    with open(sch_path) as f:
        content = f.read()
    nets = {}
    for m in re.finditer(r'\(label\s+"([^"]+)"', content):
        name = m.group(1)
        nets[name] = name
    return nets


def _build_spice_netlist(
    components: list[dict[str, Any]],
    analysis_type: str,
    analysis_params: dict[str, Any],
    supply_voltage: float,
) -> str:
    """Build a SPICE netlist from parsed components.

    Uses a simple linear topology: VCC → comp1 → comp2 → ... → GND
    Real implementation needs schematic wire tracing for accurate netlisting.
    """
    lines = ["* KiCad Agentic Studio — auto-generated SPICE netlist", ""]

    # Power supply
    lines.append(f"VCC vcc 0 DC {supply_voltage}")
    lines.append("")

    # Component instantiation — simple series chain for now
    prev_node = "vcc"
    node_idx = 1
    models_needed: set[str] = set()

    for comp in components:
        lib_id = comp["lib_id"]
        ref = comp["reference"]
        value = comp["value"]
        next_node = "0" if node_idx == len(components) else f"n{node_idx}"
        node_idx += 1

        prefix = _SPICE_PREFIX.get(lib_id, "X")

        if prefix == "R":
            # Parse resistance value (10k → 10000, 330 → 330)
            spice_val = _parse_value(value, "ohm")
            lines.append(f"{ref} {prev_node} {next_node} {spice_val}")
        elif prefix == "C":
            spice_val = _parse_value(value, "farad")
            lines.append(f"{ref} {prev_node} {next_node} {spice_val}")
        elif prefix == "L":
            spice_val = _parse_value(value, "henry")
            lines.append(f"{ref} {prev_node} {next_node} {spice_val}")
        elif prefix == "D":
            lines.append(f"{ref} {prev_node} {next_node} DLED")
            models_needed.add("Device:LED")
        elif prefix == "V":
            spice_val = _parse_value(value, "volt")
            lines.append(f"{ref} {prev_node} {next_node} DC {spice_val}")
        else:
            # Unknown — insert as resistor placeholder to keep circuit connected
            lines.append(f"R_{ref}_placeholder {prev_node} {next_node} 1k")

        prev_node = next_node

    lines.append("")

    # Add models for diodes/LEDs
    if models_needed:
        lines.append(".model DLED D(Is=2.52e-9 Rs=0.5 N=1.752 Cjo=4p M=.4 tt=20n)")
        lines.append("")

    # Analysis command
    if analysis_type == ANALYSIS_OP:
        lines.append(".op")
    elif analysis_type == ANALYSIS_DC:
        src = analysis_params.get("source", "VCC")
        start = analysis_params.get("start", 0)
        stop = analysis_params.get("stop", supply_voltage)
        step = analysis_params.get("step", 0.1)
        lines.append(f".dc {src} {start} {stop} {step}")
    elif analysis_type == ANALYSIS_TRAN:
        step = analysis_params.get("step", "1u")
        stop = analysis_params.get("stop", "1m")
        lines.append(f".tran {step} {stop}")
    elif analysis_type == ANALYSIS_AC:
        points = analysis_params.get("points", 10)
        start = analysis_params.get("start", "1")
        stop = analysis_params.get("stop", "1Meg")
        lines.append(f".ac dec {points} {start} {stop}")

    lines.append("")
    lines.append(".control")
    lines.append("run")
    lines.append("set filetype=ascii")
    lines.append("write /tmp/kicad_sim_out.raw")

    # Print node voltages for all defined nodes
    lines.append("print all")
    lines.append(".endc")
    lines.append("")
    lines.append(".end")

    return "\n".join(lines)


def _parse_value(value_str: str, unit_type: str) -> str:
    """Convert human-readable values to SPICE notation.

    Examples: '10k' → '10k', '100nF' → '100n', '5V' → '5', '1.5mH' → '1.5m'
    """
    value_str = value_str.strip()
    # Remove unit suffixes (V, Ω, F, H, A)
    cleaned = re.sub(r"[VΩFHAohm]+$", "", value_str, flags=re.IGNORECASE)
    # Normalise suffix: u→u, μ→u, n→n, p→p, k→k, M→Meg, m→m
    cleaned = cleaned.replace("μ", "u").replace("µ", "u")
    if not cleaned:
        return "1"
    return cleaned


def _parse_ngspice_output(stdout: str) -> dict[str, Any]:
    """Parse ngspice print output into structured data."""
    results: dict[str, Any] = {}
    node_voltages: dict[str, float] = {}
    currents: dict[str, float] = {}

    for line in stdout.splitlines():
        line = line.strip()
        # Match: v(n1) = 3.14159
        vm = re.match(r"v\(([^)]+)\)\s*=\s*([\d.eE+\-]+)", line)
        if vm:
            node_voltages[vm.group(1)] = float(vm.group(2))
        # Match: vcc#branch = -0.01234
        im = re.match(r"(\w+)#branch\s*=\s*([\d.eE+\-]+)", line)
        if im:
            currents[im.group(1)] = float(im.group(2))

    if node_voltages:
        results["node_voltages"] = node_voltages
    if currents:
        results["currents_A"] = currents

    return results


def simulate_circuit(
    schematic_path: str,
    analysis_type: str = ANALYSIS_OP,
    supply_voltage: float = 5.0,
    analysis_params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run a SPICE simulation on a KiCad schematic.

    Args:
        schematic_path: Absolute path to the .kicad_sch file.
        analysis_type: One of "op" (operating point), "dc", "tran", "ac".
        supply_voltage: Supply voltage in volts (default 5.0).
        analysis_params: Analysis-specific params. For "dc": {source, start, stop, step}.
                         For "tran": {step, stop}. For "ac": {points, start, stop}.

    Returns:
        Dict with success, analysis_type, node_voltages, currents, warnings, netlist.
    """
    if analysis_params is None:
        analysis_params = {}

    if not os.path.exists(schematic_path):
        return {"success": False, "error": f"Schematic not found: {schematic_path}"}

    ngspice = _find_ngspice()
    if not ngspice:
        return {
            "success": False,
            "error": (
                "ngspice not found. Install with: brew install ngspice "
                "(macOS) or apt install ngspice (Linux)"
            ),
        }

    if analysis_type not in (ANALYSIS_OP, ANALYSIS_DC, ANALYSIS_TRAN, ANALYSIS_AC):
        return {"success": False, "error": f"Unknown analysis type: {analysis_type}"}

    try:
        components = _parse_schematic_components(schematic_path)
    except Exception as e:
        return {"success": False, "error": f"Failed to parse schematic: {e}"}

    if not components:
        return {"success": False, "error": "No components found in schematic"}

    netlist = _build_spice_netlist(components, analysis_type, analysis_params, supply_voltage)

    with tempfile.TemporaryDirectory() as tmpdir:
        netlist_path = os.path.join(tmpdir, "circuit.sp")
        with open(netlist_path, "w") as f:
            f.write(netlist)

        try:
            result = subprocess.run(
                [ngspice, "-b", "-o", os.path.join(tmpdir, "sim.log"), netlist_path],
                capture_output=True,
                text=True,
                timeout=60,
            )
            stdout = result.stdout + result.stderr

            log_path = os.path.join(tmpdir, "sim.log")
            if os.path.exists(log_path):
                with open(log_path) as f:
                    stdout += f.read()

        except subprocess.TimeoutExpired:
            return {"success": False, "error": "ngspice simulation timed out after 60s"}
        except Exception as e:
            return {"success": False, "error": str(e)}

    # Parse results
    parsed = _parse_ngspice_output(stdout)
    warnings = []

    # Check for common issues
    if "error" in stdout.lower() or "fatal" in stdout.lower():
        error_lines = [
            ln for ln in stdout.splitlines() if "error" in ln.lower() or "fatal" in ln.lower()
        ]
        warnings.extend(error_lines[:5])

    # Compute derived metrics
    metrics: dict[str, Any] = {}
    if "node_voltages" in parsed and "currents_A" in parsed:
        currents = parsed["currents_A"]
        if "vcc" in currents:
            total_current_mA = abs(currents["vcc"]) * 1000
            metrics["total_current_mA"] = round(total_current_mA, 4)
            metrics["power_mW"] = round(total_current_mA * supply_voltage, 4)

    return {
        "success": True,
        "analysis_type": analysis_type,
        "supply_voltage_V": supply_voltage,
        "components_simulated": len(components),
        "node_voltages": parsed.get("node_voltages", {}),
        "currents_A": parsed.get("currents_A", {}),
        "metrics": metrics,
        "warnings": warnings,
        "netlist": netlist,
        "ngspice_path": ngspice,
    }


def register_simulation_tools(mcp: FastMCP) -> None:
    """Register simulation tools with the MCP server."""
    mcp.tool()(simulate_circuit)
    logger.info("Registered simulation tools: simulate_circuit")
