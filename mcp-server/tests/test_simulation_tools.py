"""Tests for simulation tools — no ngspice required for most tests."""

import json
import os
from unittest.mock import MagicMock, patch

import pytest

from kicad_mcp.tools.schematic_tools import (
    _BLANK_SCHEMATIC,
    _write_schematic,
    add_component,
    add_power_symbol,
)
from kicad_mcp.tools.simulation_tools import (
    ANALYSIS_AC,
    ANALYSIS_DC,
    ANALYSIS_OP,
    ANALYSIS_TRAN,
    _build_spice_netlist,
    _find_ngspice,
    _parse_ngspice_output,
    _parse_schematic_components,
    _parse_value,
    simulate_circuit,
)


@pytest.fixture()
def tmp_sch(tmp_path):
    sch = tmp_path / "test.kicad_sch"
    _write_schematic(str(sch), _BLANK_SCHEMATIC.format(uuid="aaaaaaaa-0000-0000-0000-000000000000"))
    return str(sch)


@pytest.fixture()
def populated_sch(tmp_sch):
    add_power_symbol(tmp_sch, "VCC", 50, 50)
    add_component(tmp_sch, "Device:R", "R1", "330", 100, 100)
    add_component(tmp_sch, "Device:LED", "D1", "RED", 150, 100)
    add_power_symbol(tmp_sch, "GND", 200, 150)
    return tmp_sch


# ---------------------------------------------------------------------------
# _parse_value
# ---------------------------------------------------------------------------


def test_parse_value_kilo():
    assert _parse_value("10k", "ohm") == "10k"


def test_parse_value_nano():
    assert _parse_value("100nF", "farad") == "100n"


def test_parse_value_micro():
    assert _parse_value("10uH", "henry") == "10u"


def test_parse_value_plain():
    assert _parse_value("330", "ohm") == "330"


def test_parse_value_volts():
    assert _parse_value("5V", "volt") == "5"


def test_parse_value_mega():
    assert _parse_value("1Meg", "ohm") == "1Meg"


# ---------------------------------------------------------------------------
# _parse_schematic_components
# ---------------------------------------------------------------------------


def test_parse_schematic_components_empty(tmp_sch):
    components = _parse_schematic_components(tmp_sch)
    # Power symbols only — references starting with # are excluded
    real = [c for c in components if not c["reference"].startswith("#")]
    assert isinstance(real, list)


def test_parse_schematic_components_with_parts(populated_sch):
    components = _parse_schematic_components(populated_sch)
    refs = [c["reference"] for c in components]
    assert "R1" in refs
    assert "D1" in refs


# ---------------------------------------------------------------------------
# _build_spice_netlist
# ---------------------------------------------------------------------------


def test_build_spice_netlist_op():
    comps = [{"lib_id": "Device:R", "reference": "R1", "value": "330"}]
    netlist = _build_spice_netlist(comps, ANALYSIS_OP, {}, 5.0)
    assert "VCC" in netlist
    assert "R1" in netlist
    assert ".op" in netlist
    assert ".end" in netlist


def test_build_spice_netlist_tran():
    comps = [{"lib_id": "Device:R", "reference": "R1", "value": "1k"}]
    netlist = _build_spice_netlist(comps, ANALYSIS_TRAN, {"step": "1u", "stop": "1m"}, 5.0)
    assert ".tran 1u 1m" in netlist


def test_build_spice_netlist_dc():
    comps = [{"lib_id": "Device:R", "reference": "R1", "value": "1k"}]
    netlist = _build_spice_netlist(comps, ANALYSIS_DC, {"source": "VCC", "start": 0, "stop": 5, "step": 0.1}, 5.0)
    assert ".dc VCC 0 5 0.1" in netlist


def test_build_spice_netlist_led_adds_model():
    comps = [{"lib_id": "Device:LED", "reference": "D1", "value": "RED"}]
    netlist = _build_spice_netlist(comps, ANALYSIS_OP, {}, 5.0)
    assert ".model DLED" in netlist
    assert "D1" in netlist


def test_build_spice_netlist_multi_component():
    comps = [
        {"lib_id": "Device:R", "reference": "R1", "value": "330"},
        {"lib_id": "Device:LED", "reference": "D1", "value": "RED"},
    ]
    netlist = _build_spice_netlist(comps, ANALYSIS_OP, {}, 5.0)
    assert "R1" in netlist
    assert "D1" in netlist
    # Series chain: n1 connects R1 output to D1 input
    assert "n1" in netlist


# ---------------------------------------------------------------------------
# _parse_ngspice_output
# ---------------------------------------------------------------------------


def test_parse_ngspice_output_node_voltages():
    stdout = "v(n1) = 3.30000\nv(vcc) = 5.00000\n"
    result = _parse_ngspice_output(stdout)
    assert result["node_voltages"]["n1"] == pytest.approx(3.3)
    assert result["node_voltages"]["vcc"] == pytest.approx(5.0)


def test_parse_ngspice_output_currents():
    stdout = "vcc#branch = -0.015120\n"
    result = _parse_ngspice_output(stdout)
    assert result["currents_A"]["vcc"] == pytest.approx(-0.01512)


def test_parse_ngspice_output_empty():
    result = _parse_ngspice_output("")
    assert result == {}


# ---------------------------------------------------------------------------
# simulate_circuit — mocked
# ---------------------------------------------------------------------------


def test_simulate_circuit_missing_schematic(tmp_path):
    result = simulate_circuit(str(tmp_path / "nope.kicad_sch"))
    assert result["success"] is False
    assert "not found" in result["error"]


def test_simulate_circuit_no_ngspice(populated_sch):
    with patch("kicad_mcp.tools.simulation_tools._find_ngspice", return_value=None):
        result = simulate_circuit(populated_sch)
    assert result["success"] is False
    assert "ngspice" in result["error"].lower()


def test_simulate_circuit_invalid_analysis(populated_sch):
    with patch("kicad_mcp.tools.simulation_tools._find_ngspice", return_value="/usr/bin/ngspice"):
        result = simulate_circuit(populated_sch, analysis_type="invalid")
    assert result["success"] is False
    assert "Unknown analysis" in result["error"]


def test_simulate_circuit_op_mocked(populated_sch):
    def fake_run(*args, **kwargs):
        m = MagicMock()
        m.returncode = 0
        m.stdout = "v(n1) = 3.30000\nvcc#branch = -0.01500\n"
        m.stderr = ""
        return m

    with patch("kicad_mcp.tools.simulation_tools._find_ngspice", return_value="/usr/bin/ngspice"):
        with patch("subprocess.run", side_effect=fake_run):
            result = simulate_circuit(populated_sch, analysis_type=ANALYSIS_OP, supply_voltage=5.0)

    assert result["success"] is True
    assert result["analysis_type"] == ANALYSIS_OP
    assert result["supply_voltage_V"] == 5.0
    assert result["components_simulated"] >= 1
    assert "netlist" in result


def test_simulate_circuit_timeout(populated_sch):
    import subprocess

    with patch("kicad_mcp.tools.simulation_tools._find_ngspice", return_value="/usr/bin/ngspice"):
        with patch(
            "subprocess.run",
            side_effect=subprocess.TimeoutExpired(cmd="ngspice", timeout=60),
        ):
            result = simulate_circuit(populated_sch)
    assert result["success"] is False
    assert "timed out" in result["error"]
