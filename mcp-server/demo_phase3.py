"""Phase 3 end-to-end demo — run this to manually verify everything works."""

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(__file__))

from kicad_mcp.tools.schematic_tools import (
    add_component,
    add_power_symbol,
    create_schematic_project,
)
from kicad_mcp.tools.simulation_tools import simulate_circuit
from kicad_mcp.tools.virtual_component_tools import create_virtual_component, list_known_virtual_parts
from kicad_mcp.tools.component_search_tools import generate_bom, search_lcsc

SEP = "-" * 60


def section(title):
    print(f"\n{SEP}")
    print(f"  {title}")
    print(SEP)


def check(label, result):
    ok = result.get("success", False)
    icon = "✓" if ok else "✗"
    print(f"  {icon} {label}")
    if not ok:
        print(f"    ERROR: {result.get('error', 'unknown')}")
    return ok


# ---------------------------------------------------------------------------
# Setup — create a real schematic
# ---------------------------------------------------------------------------
section("SETUP — Create schematic")

tmpdir = tempfile.mkdtemp(prefix="kicad_phase3_demo_")
print(f"  Working dir: {tmpdir}")

r = create_schematic_project(tmpdir, "phase3_demo")
check("create_schematic_project", r)
sch = r["schematic_path"]

add_power_symbol(sch, "+5V", 50, 50)
add_component(sch, "Device:R", "R1", "330", 100, 100)
add_component(sch, "Device:LED", "D1", "RED", 150, 100)
add_power_symbol(sch, "GND", 200, 150)
print(f"  Added: +5V, R1 (330Ω), D1 (LED), GND")

# ---------------------------------------------------------------------------
# Track A — Simulation
# ---------------------------------------------------------------------------
section("TRACK A — ngspice Simulation")

result = simulate_circuit(sch, analysis_type="op", supply_voltage=5.0)
if check("simulate_circuit (operating point)", result):
    print(f"  Components simulated : {result['components_simulated']}")
    print(f"  ngspice path         : {result['ngspice_path']}")
    if result.get("node_voltages"):
        print(f"  Node voltages        : {result['node_voltages']}")
    if result.get("metrics"):
        m = result["metrics"]
        print(f"  Total current        : {m.get('total_current_mA', '?')} mA")
        print(f"  Power consumption    : {m.get('power_mW', '?')} mW")
    if result.get("warnings"):
        print(f"  Warnings             : {result['warnings']}")
    print(f"\n  --- SPICE Netlist ---")
    for line in result["netlist"].splitlines()[:15]:
        print(f"  {line}")
    print(f"  ...")

# ---------------------------------------------------------------------------
# Track B — Virtual Components
# ---------------------------------------------------------------------------
section("TRACK B — Virtual Components")

r = list_known_virtual_parts()
if check("list_known_virtual_parts", r):
    print(f"  Pre-built parts ({r['count']}):")
    for p in r["parts"]:
        print(f"    - {p['name']:20s}  {p['pin_count']} pins  — {p['description']}")

print()
r = create_virtual_component(sch, "ESP32-WROOM-32", "U1", "ESP32-WROOM-32", 200, 100)
if check("create_virtual_component (ESP32-WROOM-32)", r):
    print(f"  lib_id     : {r['lib_id']}")
    print(f"  pin_count  : {r['pin_count']}")
    print(f"  known_part : {r['is_known_part']}")

print()
r = create_virtual_component(
    sch,
    "MyCustomSensor",
    "U2",
    "MyCustomSensor",
    250,
    100,
    pins=[
        {"name": "VCC", "number": "1", "type": "pwr_in"},
        {"name": "GND", "number": "2", "type": "pwr_in"},
        {"name": "DATA", "number": "3", "type": "output"},
        {"name": "CS",   "number": "4", "type": "input"},
    ],
    description="Custom 4-pin sensor",
)
check("create_virtual_component (custom 4-pin sensor)", r)
if r.get("success"):
    print(f"  pin_count  : {r['pin_count']}")

# ---------------------------------------------------------------------------
# Track C — LCSC Component Search
# ---------------------------------------------------------------------------
section("TRACK C — LCSC Component Search (requires internet)")

print("  Searching for '330 ohm resistor 0402'...")
r = search_lcsc("330 ohm resistor 0402", max_results=3)
if check("search_lcsc", r):
    print(f"  Found {r['total_found']} result(s):")
    for p in r["results"]:
        price = p["prices_usd"][0]["usd"] if p["prices_usd"] else "?"
        print(f"    {p['lcsc_part']:10s}  {p['manufacturer']:15s}  {p['package']:8s}  stock={p['stock']:,}  ${price}/unit")
else:
    print("  (offline or LCSC unreachable — that's OK, sourcing needs internet)")

print()
print("  Generating BOM (no LCSC lookup)...")
r = generate_bom(sch, search_lcsc_parts=False)
if check("generate_bom (offline)", r):
    print(f"  Total parts: {r['total_parts']}")
    for e in r["bom"]:
        print(f"    {e['reference']:5s}  {e['value']:20s}  {e['lib_id']}")

# ---------------------------------------------------------------------------
# Result
# ---------------------------------------------------------------------------
section("RESULT")
print(f"  Schematic written to: {sch}")
print(f"  Open it in KiCad to verify virtual components (ESP32, custom sensor) appear.")
print()
print("  Phase 3 demo complete.")
