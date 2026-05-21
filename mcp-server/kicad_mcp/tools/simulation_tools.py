"""Simulation tools — real-world SPICE simulation via kicad-cli + ngspice."""

import logging
import os
import re
import shutil
import subprocess
import tempfile
from typing import Any

from fastmcp import FastMCP

logger = logging.getLogger(__name__)

# ─── Component ratings database ──────────────────────────────────────────────
# (max_current_mA, max_voltage_V, max_power_mW)
_COMPONENT_RATINGS: dict[str, dict[str, float]] = {
    "Device:R":      {"max_power_mW": 250,  "max_voltage_V": 200},
    "Device:C":      {"max_voltage_V": 25},
    "Device:L":      {"max_current_mA": 500, "max_voltage_V": 50},
    "Device:D":      {"max_current_mA": 1000, "max_voltage_V": 100, "max_power_mW": 1000},
    "Device:LED":    {"max_current_mA": 30,  "max_voltage_V": 3.5, "max_power_mW": 100},
    "Device:Zener":  {"max_power_mW": 500,  "max_voltage_V": 50},
    "Device:Q_NPN":  {"max_current_mA": 600, "max_voltage_V": 40,  "max_power_mW": 500},
    "Device:Q_PNP":  {"max_current_mA": 600, "max_voltage_V": 40,  "max_power_mW": 500},
    "Device:NMOS":   {"max_current_mA": 200, "max_voltage_V": 60,  "max_power_mW": 400},
    "Device:PMOS":   {"max_current_mA": 200, "max_voltage_V": 60,  "max_power_mW": 400},
}

# Battery capacity database (mAh)
_BATTERY_CAPACITY: dict[str, float] = {
    "CR2032": 220,
    "CR2025": 160,
    "AA":     2500,
    "AAA":    1000,
    "9V":     550,
    "18650":  3000,
    "LiPo":   2000,
}

# Reference design patterns — (required component types, name, description)
_REFERENCE_DESIGNS = [
    ({"R", "LED"},              "LED current-limiting driver",
     "R sets forward current: I = (Vcc - Vf) / R. Standard Vf≈2V, I≈20mA → R = (Vcc-2)/0.02"),
    ({"R", "C"},                "RC low-pass filter",
     "Cutoff: f = 1/(2πRC). For audio (3.4kHz), use R=1k, C=47nF"),
    ({"R", "C", "L"},           "RLC band-pass filter",
     "Resonant frequency: f = 1/(2π√LC). Q = (1/R)√(L/C)"),
    ({"R", "Q_NPN", "R"},       "Common-emitter NPN amplifier",
     "Voltage gain ≈ -Rc/Re. Bias: Vb ≈ 0.7V. Ic = β × Ib"),
    ({"R", "Q_PNP"},            "PNP switch / high-side driver",
     "Q on when Vb < Ve - 0.7V. Ic(max) limited by Rc"),
    ({"L", "C", "D"},           "Boost converter (inductor + diode + cap)",
     "Vout = Vin / (1-D). Efficiency ~85-90%. Requires switching controller."),
    ({"R", "R", "C"},           "RC voltage divider + filter",
     "Vout = Vin × R2/(R1+R2). Add C across R2 for low-pass."),
    ({"NMOS", "R"},             "MOSFET low-side switch",
     "Vgs must exceed Vth (typ 2-4V). Ron typically <0.1Ω for logic-level MOSFETs"),
    ({"R", "Zener"},            "Zener voltage regulator",
     "Vout = Vz. R = (Vin - Vz) / (Iz + Iload). Min Iz ≈ 5mA for stability"),
    ({"R", "C", "R", "C"},      "Two-stage RC filter / timing network",
     "Cascaded RC stages. Each stage: fc = 1/(2πRC). Total rolloff: -40dB/dec"),
]


# ─── ngspice / kicad-cli discovery ────────────────────────────────────────────

def _find_ngspice() -> str | None:
    found = shutil.which("ngspice")
    if found:
        return found
    for p in ["/opt/homebrew/bin/ngspice", "/usr/local/bin/ngspice", "/usr/bin/ngspice"]:
        if os.path.exists(p):
            return p
    return None


def _find_kicad_cli() -> str | None:
    found = shutil.which("kicad-cli")
    if found:
        return found
    for p in [
        "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli",
        "/usr/bin/kicad-cli",
        "/usr/local/bin/kicad-cli",
    ]:
        if os.path.exists(p):
            return p
    return None


# ─── Netlist generation ────────────────────────────────────────────────────────

def _export_spice_netlist(sch_path: str, out_dir: str) -> tuple[str, list[str]]:
    """Export a real SPICE netlist via kicad-cli. Returns (netlist_path, warnings)."""
    cli = _find_kicad_cli()
    warnings: list[str] = []
    out_path = os.path.join(out_dir, "circuit.sp")

    if cli:
        result = subprocess.run(
            [cli, "sch", "export", "netlist",
             "--format", "spice",
             "--output", out_path,
             sch_path],
            capture_output=True, text=True, timeout=30,
        )
        if result.returncode == 0 and os.path.exists(out_path):
            return out_path, warnings
        warnings.append(f"kicad-cli netlist export failed: {result.stderr[:200]}")

    # Fallback: build approximate netlist from schematic parsing
    warnings.append("Using approximate netlist (kicad-cli unavailable) — topology may differ")
    components = _parse_schematic_components(sch_path)
    nets = _parse_schematic_nets(sch_path)
    netlist = _build_approximate_netlist(components, nets)
    with open(out_path, "w") as f:
        f.write(netlist)
    return out_path, warnings


def _parse_schematic_components(sch_path: str) -> list[dict[str, Any]]:
    with open(sch_path) as f:
        content = f.read()
    components: list[dict[str, Any]] = []
    for m in re.finditer(r"\(symbol\s*\(lib_id", content):
        start = m.start()
        depth = 0
        end = start
        for i, ch in enumerate(content[start:]):
            if ch == "(": depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    end = start + i + 1
                    break
        block = content[start:end]
        lib_id_m = re.search(r'\(lib_id\s*"([^"]+)"\)', block)
        ref_m    = re.search(r'\(property\s+"Reference"\s+"([^"]+)"', block)
        val_m    = re.search(r'\(property\s+"Value"\s+"([^"]+)"', block)
        if lib_id_m and ref_m and val_m:
            ref = ref_m.group(1)
            if not ref.startswith("#") and ref != "~":
                components.append({
                    "lib_id": lib_id_m.group(1),
                    "reference": ref,
                    "value": val_m.group(1),
                })
    return components


def _parse_schematic_nets(sch_path: str) -> dict[str, str]:
    with open(sch_path) as f:
        content = f.read()
    nets: dict[str, str] = {}
    for m in re.finditer(r'\(net_label\s+"([^"]+)"', content):
        nets[m.group(1)] = m.group(1)
    for m in re.finditer(r'\(label\s+"([^"]+)"', content):
        nets[m.group(1)] = m.group(1)
    return nets


def _parse_value(value_str: str) -> str:
    v = value_str.strip()
    v = re.sub(r"[VΩFHAohm]+$", "", v, flags=re.IGNORECASE)
    v = v.replace("μ", "u").replace("µ", "u")
    return v or "1"


def _build_approximate_netlist(
    components: list[dict[str, Any]],
    nets: dict[str, str],
) -> str:
    """Fallback: simple series chain when kicad-cli unavailable."""
    lines = ["* KiCad Agentic Studio — approximate SPICE netlist (series chain)", ""]
    lines.append("VCC vcc 0 DC 5")
    lines.append("")
    prev = "vcc"
    idx = 1
    models: set[str] = set()
    for i, comp in enumerate(components):
        lib = comp["lib_id"]
        ref = comp["reference"]
        val = comp["value"]
        nxt = "0" if i == len(components) - 1 else f"n{idx}"
        idx += 1
        if "R" in lib or lib == "Device:R":
            lines.append(f"{ref} {prev} {nxt} {_parse_value(val)}")
        elif lib in ("Device:LED", "Device:D", "Device:Zener"):
            lines.append(f"{ref} {prev} {nxt} DLED")
            models.add("Device:LED")
        elif lib == "Device:C":
            lines.append(f"{ref} {prev} {nxt} {_parse_value(val)}")
        elif lib == "Device:L":
            lines.append(f"{ref} {prev} {nxt} {_parse_value(val)}")
        elif lib in ("Device:Battery", "Device:Battery_Cell"):
            v = _parse_value(val)
            lines.append(f"{ref} {prev} {nxt} DC {v}")
        else:
            lines.append(f"R_{ref}_stub {prev} {nxt} 1k")
        prev = nxt
    lines.append("")
    if models:
        lines.append(".model DLED D(Is=2.52e-9 Rs=0.5 N=1.752 Cjo=4p M=.4 tt=20n)")
        lines.append("")
    return "\n".join(lines)


# ─── ngspice runner ────────────────────────────────────────────────────────────

def _make_ngspice_control(
    analysis_type: str,
    analysis_params: dict[str, Any],
    supply_voltage: float,
    raw_path: str,
) -> str:
    """Append .control block to netlist for batch mode."""
    lines = []
    if analysis_type == "op":
        lines.append(".op")
    elif analysis_type == "dc":
        src   = analysis_params.get("source", "VCC")
        start = analysis_params.get("start", 0)
        stop  = analysis_params.get("stop", supply_voltage)
        step  = analysis_params.get("step", 0.1)
        lines.append(f".dc {src} {start} {stop} {step}")
    elif analysis_type == "tran":
        step = analysis_params.get("step", "1u")
        stop = analysis_params.get("stop", "1m")
        lines.append(f".tran {step} {stop}")
    elif analysis_type == "ac":
        pts   = analysis_params.get("points", 20)
        fstart = analysis_params.get("start", "1")
        fstop  = analysis_params.get("stop", "1Meg")
        lines.append(f".ac dec {pts} {fstart} {fstop}")
    lines.append(".control")
    lines.append("run")
    lines.append("set filetype=ascii")
    lines.append(f"write {raw_path}")
    lines.append("print all")
    lines.append(".endc")
    lines.append(".end")
    return "\n".join(lines)


def _run_ngspice(netlist_path: str, raw_path: str, tmpdir: str) -> tuple[str, int]:
    """Run ngspice in batch mode. Returns (combined output, returncode)."""
    ngspice = _find_ngspice()
    if not ngspice:
        return "", -1
    log_path = os.path.join(tmpdir, "sim.log")
    result = subprocess.run(
        [ngspice, "-b", "-o", log_path, netlist_path],
        capture_output=True, text=True, timeout=60,
    )
    out = result.stdout + result.stderr
    if os.path.exists(log_path):
        with open(log_path) as f:
            out += f.read()
    return out, result.returncode


# ─── .raw file parser ──────────────────────────────────────────────────────────

def _parse_raw_file(raw_path: str) -> dict[str, Any]:
    """Parse ngspice ASCII .raw file into structured data.

    Returns {
        "variables": ["time", "v(n1)", ...],
        "points": int,
        "vectors": {"time": [...], "v(n1)": [...], ...},
        "plot_name": str,
    }
    """
    if not os.path.exists(raw_path):
        return {}
    with open(raw_path) as f:
        content = f.read()

    result: dict[str, Any] = {"variables": [], "points": 0, "vectors": {}, "plot_name": ""}
    lines = content.splitlines()
    i = 0
    var_names: list[str] = []
    n_vars = 0
    n_points = 0

    while i < len(lines):
        line = lines[i].strip()
        if line.startswith("Plotname:"):
            result["plot_name"] = line.split(":", 1)[1].strip()
        elif line.startswith("No. Variables:"):
            n_vars = int(line.split(":")[1].strip())
        elif line.startswith("No. Points:"):
            n_points = int(line.split(":")[1].strip())
            result["points"] = n_points
        elif line == "Variables:":
            i += 1
            while i < len(lines) and lines[i].strip() and not lines[i].startswith("Values"):
                parts = lines[i].strip().split()
                if len(parts) >= 2:
                    var_names.append(parts[1].lower())
                i += 1
            result["variables"] = var_names
            for v in var_names:
                result["vectors"][v] = []
            continue
        elif line == "Values:":
            i += 1
            # Values block: each point starts with "index val0 val1 ..." possibly multiline
            current_vals: list[float] = []
            while i < len(lines):
                vline = lines[i].strip()
                if not vline:
                    i += 1
                    continue
                nums = vline.split()
                for num in nums:
                    try:
                        current_vals.append(float(num))
                    except ValueError:
                        pass
                # Each point has 1 index + n_vars values
                expected = n_vars + 1
                while len(current_vals) >= expected:
                    point_vals = current_vals[:expected]
                    current_vals = current_vals[expected:]
                    for j, name in enumerate(var_names):
                        result["vectors"][name].append(point_vals[j + 1])
                i += 1
            continue
        i += 1

    return result


def _raw_to_waveform(raw: dict[str, Any], max_points: int = 500) -> list[dict[str, Any]]:
    """Convert raw parsed data to [{t: ..., "v(n1)": ..., ...}, ...] for Recharts."""
    if not raw or "vectors" not in raw:
        return []
    time_key = next((k for k in raw["vectors"] if k in ("time", "frequency")), None)
    if not time_key:
        return []
    time_vals = raw["vectors"][time_key]
    n = len(time_vals)
    if n == 0:
        return []
    step = max(1, n // max_points)
    signal_keys = [k for k in raw["variables"] if k != time_key and k not in ("0",)]
    rows = []
    for idx in range(0, n, step):
        row: dict[str, Any] = {"t": round(time_vals[idx], 9)}
        for k in signal_keys:
            vals = raw["vectors"].get(k, [])
            if idx < len(vals):
                row[k] = round(vals[idx], 6)
        rows.append(row)
    return rows


# ─── Analysis helpers ──────────────────────────────────────────────────────────

def _parse_op_from_stdout(stdout: str) -> dict[str, Any]:
    """Extract OP voltages and currents from ngspice print output."""
    node_voltages: dict[str, float] = {}
    currents: dict[str, float] = {}
    for line in stdout.splitlines():
        line = line.strip()
        vm = re.match(r"v\(([^)]+)\)\s*=\s*([\d.eE+\-]+)", line, re.IGNORECASE)
        if vm:
            node_voltages[vm.group(1)] = float(vm.group(2))
        im = re.match(r"(\w+)#branch\s*=\s*([\d.eE+\-]+)", line, re.IGNORECASE)
        if im:
            currents[im.group(1)] = float(im.group(2))
    return {"node_voltages": node_voltages, "currents_A": currents}


def _check_component_stress(
    components: list[dict[str, Any]],
    node_voltages: dict[str, float],
    currents_A: dict[str, float],
    supply_voltage: float,
) -> list[dict[str, Any]]:
    """Check each component against typical ratings. Returns traffic-light status."""
    results = []
    for comp in components:
        lib = comp["lib_id"]
        ref = comp["reference"]
        val = comp["value"]
        ratings = _COMPONENT_RATINGS.get(lib, {})

        # Estimate actual current through component (use VCC branch as proxy)
        actual_current_mA = abs(currents_A.get(ref.lower(), currents_A.get("vcc", 0))) * 1000
        actual_voltage_V  = supply_voltage  # conservative: assume full supply across it

        status = "pass"
        issues: list[str] = []

        max_i = ratings.get("max_current_mA")
        if max_i and actual_current_mA > max_i * 0.9:
            status = "fail" if actual_current_mA > max_i else "warn"
            issues.append(f"Current {actual_current_mA:.1f}mA near limit {max_i}mA")

        max_v = ratings.get("max_voltage_V")
        if max_v and actual_voltage_V > max_v * 0.9:
            status = "fail" if actual_voltage_V > max_v else "warn"
            issues.append(f"Voltage {actual_voltage_V:.1f}V near limit {max_v}V")

        max_p = ratings.get("max_power_mW")
        if max_p:
            actual_power_mW = actual_current_mA * actual_voltage_V
            if actual_power_mW > max_p * 0.9:
                status = "fail" if actual_power_mW > max_p else "warn"
                issues.append(f"Power {actual_power_mW:.1f}mW near limit {max_p}mW")

        results.append({
            "reference": ref,
            "value": val,
            "lib_id": lib,
            "status": status,
            "actual_current_mA": round(actual_current_mA, 3),
            "actual_voltage_V": round(actual_voltage_V, 3),
            "max_current_mA": max_i,
            "max_voltage_V": max_v,
            "max_power_mW": ratings.get("max_power_mW"),
            "issues": issues,
        })
    return results


def _estimate_battery_life(
    total_current_mA: float,
    battery_type: str = "CR2032",
) -> dict[str, Any]:
    capacity = _BATTERY_CAPACITY.get(battery_type, 220)
    if total_current_mA <= 0:
        return {"battery_type": battery_type, "hours": None, "note": "No current draw detected"}
    hours = capacity / total_current_mA
    return {
        "battery_type": battery_type,
        "capacity_mAh": capacity,
        "current_draw_mA": round(total_current_mA, 3),
        "estimated_hours": round(hours, 1),
        "estimated_days": round(hours / 24, 1),
    }


def _match_reference_design(components: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Match circuit topology to known reference patterns."""
    type_set: set[str] = set()
    for comp in components:
        lib = comp["lib_id"]
        # Extract short type from lib_id (e.g. "Device:R" → "R")
        short = lib.split(":")[-1] if ":" in lib else lib
        type_set.add(short)

    best_match = None
    best_score = 0
    for pattern_types, name, description in _REFERENCE_DESIGNS:
        overlap = len(pattern_types & type_set)
        score = overlap / len(pattern_types)
        if overlap > 0 and score > best_score:
            best_score = score
            best_match = {
                "name": name,
                "match_score": round(score, 2),
                "description": description,
                "matched_types": list(pattern_types & type_set),
                "extra_types": list(type_set - pattern_types),
            }
    return best_match


def _fault_inject_and_simulate(
    netlist_path: str,
    component_ref: str,
    fault_mode: str,
    raw_dir: str,
) -> dict[str, Any]:
    """Inject a fault (open/short) into the netlist, re-simulate, return delta."""
    with open(netlist_path) as f:
        original = f.read()

    faulted = original
    if fault_mode == "open":
        # Replace component line with very high resistance
        faulted = re.sub(
            rf"^({re.escape(component_ref)}\s+\S+\s+\S+)\s+.*$",
            rf"\1 1G",
            faulted, flags=re.MULTILINE | re.IGNORECASE,
        )
    elif fault_mode == "short":
        # Replace component with 0.001 ohm (short)
        faulted = re.sub(
            rf"^({re.escape(component_ref)}\s+\S+\s+\S+)\s+.*$",
            rf"\1 0.001",
            faulted, flags=re.MULTILINE | re.IGNORECASE,
        )

    fault_path = os.path.join(raw_dir, f"fault_{component_ref}_{fault_mode}.sp")
    with open(fault_path, "w") as f:
        f.write(faulted)

    raw_path = os.path.join(raw_dir, f"fault_{component_ref}_{fault_mode}.raw")
    stdout, rc = _run_ngspice(fault_path, raw_path, raw_dir)
    op = _parse_op_from_stdout(stdout)
    raw = _parse_raw_file(raw_path)

    return {
        "component": component_ref,
        "fault_mode": fault_mode,
        "node_voltages": op.get("node_voltages", {}),
        "currents_A": op.get("currents_A", {}),
        "sim_ok": rc == 0,
    }


# ─── AI fallback (when ngspice unavailable) ───────────────────────────────────

def _ai_estimate_results(netlist: str, analysis_type: str) -> dict[str, Any]:
    """Estimate simulation results from netlist text without running ngspice.

    Returns a structured estimate with node voltages and key metrics.
    This is a best-effort approximation for when ngspice is not installed.
    """
    # Parse basic values from netlist
    node_voltages: dict[str, float] = {}
    currents_A: dict[str, float] = {}
    warnings = ["AI-estimated results — install ngspice for accurate simulation"]

    # Find power supply
    vcc_match = re.search(r"^VCC\s+vcc\s+0\s+DC\s+([\d.]+)", netlist, re.MULTILINE | re.IGNORECASE)
    supply_v = float(vcc_match.group(1)) if vcc_match else 5.0
    node_voltages["vcc"] = supply_v

    # Find resistors and compute current divider
    resistors = re.findall(r"^R\w+\s+\S+\s+\S+\s+([\d.kKmMuU]+)", netlist, re.MULTILINE)
    total_r = 0.0
    for r in resistors:
        total_r += _spice_val_to_float(r)
    if total_r > 0:
        est_current = supply_v / total_r
        currents_A["vcc"] = -est_current
        node_voltages["n1"] = supply_v * 0.5  # rough mid-point

    return {
        "node_voltages": node_voltages,
        "currents_A": currents_A,
        "warnings": warnings,
        "ai_estimated": True,
    }


def _spice_val_to_float(val_str: str) -> float:
    """Convert SPICE value string to float (10k → 10000, 100n → 1e-7)."""
    multipliers = {"T": 1e12, "G": 1e9, "Meg": 1e6, "meg": 1e6, "k": 1e3, "K": 1e3,
                   "m": 1e-3, "u": 1e-6, "n": 1e-9, "p": 1e-12, "f": 1e-15}
    s = val_str.strip()
    for suffix, mult in sorted(multipliers.items(), key=lambda x: -len(x[0])):
        if s.endswith(suffix):
            try:
                return float(s[: -len(suffix)]) * mult
            except ValueError:
                pass
    try:
        return float(s)
    except ValueError:
        return 1.0


# ─── Main simulation entry point ──────────────────────────────────────────────

def simulate_circuit(
    schematic_path: str,
    analysis_type: str = "op",
    supply_voltage: float = 5.0,
    analysis_params: dict[str, Any] | None = None,
    battery_type: str = "CR2032",
    fault_component: str = "",
    fault_mode: str = "",
    run_fault_analysis: bool = False,
) -> dict[str, Any]:
    """Run a full SPICE simulation on a KiCad schematic.

    Uses kicad-cli to export a real netlist, runs ngspice for accurate results.
    Falls back to AI estimation if ngspice is unavailable.

    Args:
        schematic_path:    Absolute path to .kicad_sch file.
        analysis_type:     "op" | "dc" | "tran" | "ac"
        supply_voltage:    VCC in volts (used for OP and battery estimates).
        analysis_params:   Analysis-specific params (dc: start/stop/step,
                           tran: step/stop, ac: points/start/stop).
        battery_type:      Battery model for runtime estimate (CR2032/AA/9V/…).
        fault_component:   Reference of component to fault-inject (e.g. "R1").
        fault_mode:        "open" or "short" — only used with fault_component.
        run_fault_analysis: Run fault injection on ALL components automatically.

    Returns structured dict with node_voltages, waveform_data, stress_table,
    battery_estimate, reference_design, fault_results, ai_analysis.
    """
    if analysis_params is None:
        analysis_params = {}

    if not os.path.exists(schematic_path):
        return {"success": False, "error": f"Schematic not found: {schematic_path}"}

    if analysis_type not in ("op", "dc", "tran", "ac"):
        return {"success": False, "error": f"Unknown analysis type: {analysis_type}"}

    try:
        components = _parse_schematic_components(schematic_path)
    except Exception as e:
        return {"success": False, "error": f"Failed to parse schematic: {e}"}

    if not components:
        return {"success": False, "error": "No components found in schematic"}

    # Reference design matching (no simulation needed)
    reference_design = _match_reference_design(components)

    with tempfile.TemporaryDirectory() as tmpdir:
        raw_path = os.path.join(tmpdir, "sim.raw")

        # Step 1: Export real netlist via kicad-cli (or approximate fallback)
        netlist_path, netlist_warnings = _export_spice_netlist(schematic_path, tmpdir)

        # Step 2: Append analysis + control block
        with open(netlist_path) as f:
            netlist_base = f.read()

        # Strip any existing .end so we can append control
        netlist_base = re.sub(r"\.end\s*$", "", netlist_base, flags=re.IGNORECASE | re.MULTILINE)
        control_block = _make_ngspice_control(analysis_type, analysis_params, supply_voltage, raw_path)
        full_netlist = netlist_base + "\n" + control_block

        with open(netlist_path, "w") as f:
            f.write(full_netlist)

        # Step 3: Run simulation
        ngspice = _find_ngspice()
        ai_estimated = False
        stdout = ""
        sim_ok = False

        if ngspice:
            stdout, rc = _run_ngspice(netlist_path, raw_path, tmpdir)
            sim_ok = rc == 0 or os.path.exists(raw_path)
        else:
            netlist_warnings.append(
                "ngspice not found — using AI estimation. "
                "Install: brew install ngspice (macOS) or apt install ngspice (Linux)"
            )

        # Step 4: Parse results
        if ngspice and sim_ok:
            raw_data = _parse_raw_file(raw_path)
            op_data  = _parse_op_from_stdout(stdout)
            node_voltages = op_data.get("node_voltages", {})
            currents_A    = op_data.get("currents_A", {})
            # Also pull from raw vectors for OP if stdout parse empty
            if not node_voltages and raw_data.get("vectors"):
                for k, vals in raw_data["vectors"].items():
                    if k.startswith("v(") and vals:
                        node_voltages[k[2:-1]] = vals[0]
                for k, vals in raw_data["vectors"].items():
                    if "#branch" in k and vals:
                        currents_A[k.replace("#branch", "")] = vals[0]
            waveform_data = _raw_to_waveform(raw_data) if analysis_type in ("tran", "ac", "dc") else None
        else:
            est = _ai_estimate_results(full_netlist, analysis_type)
            node_voltages = est["node_voltages"]
            currents_A    = est["currents_A"]
            waveform_data = None
            ai_estimated  = True
            netlist_warnings.extend(est["warnings"])

        # Step 5: Derived metrics
        total_current_mA = abs(currents_A.get("vcc", 0)) * 1000
        metrics: dict[str, Any] = {}
        if total_current_mA > 0:
            metrics["total_current_mA"] = round(total_current_mA, 4)
            metrics["power_mW"] = round(total_current_mA * supply_voltage, 4)

        # Step 6: Component stress check
        stress_table = _check_component_stress(components, node_voltages, currents_A, supply_voltage)
        overall_status = (
            "fail" if any(s["status"] == "fail" for s in stress_table) else
            "warn" if any(s["status"] == "warn" for s in stress_table) else
            "pass"
        )

        # Step 7: Battery estimate
        battery_estimate = _estimate_battery_life(total_current_mA, battery_type)

        # Step 8: Fault injection (single component or all)
        fault_results: list[dict[str, Any]] = []
        if fault_component and fault_mode:
            fault_results.append(_fault_inject_and_simulate(
                netlist_path, fault_component, fault_mode, tmpdir,
            ))
        elif run_fault_analysis and ngspice:
            for comp in components[:5]:  # limit to 5 to keep it fast
                for mode in ("open", "short"):
                    fault_results.append(_fault_inject_and_simulate(
                        netlist_path, comp["reference"], mode, tmpdir,
                    ))

        # Step 9: Ngspice error/warning extraction
        sim_warnings = list(netlist_warnings)
        if stdout:
            for line in stdout.splitlines():
                lo = line.lower()
                if any(w in lo for w in ("error", "fatal", "abort", "singular")):
                    sim_warnings.append(line.strip()[:120])

        return {
            "success": True,
            "analysis_type": analysis_type,
            "supply_voltage_V": supply_voltage,
            "components_simulated": len(components),
            "components": [{"reference": c["reference"], "value": c["value"], "lib_id": c["lib_id"]} for c in components],
            # Core results
            "node_voltages": node_voltages,
            "currents_A": currents_A,
            "metrics": metrics,
            "waveform_data": waveform_data,
            # Analysis cards
            "overall_status": overall_status,
            "stress_table": stress_table,
            "battery_estimate": battery_estimate,
            "reference_design": reference_design,
            "fault_results": fault_results,
            # Meta
            "ai_estimated": ai_estimated,
            "ngspice_available": ngspice is not None,
            "kicad_cli_available": _find_kicad_cli() is not None,
            "warnings": sim_warnings,
            "netlist": full_netlist,
        }


def register_simulation_tools(mcp: FastMCP) -> None:
    mcp.tool()(simulate_circuit)
    logger.info("Registered simulation tools: simulate_circuit")
