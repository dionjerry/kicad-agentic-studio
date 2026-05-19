"""Tests for schematic generation tools — no KiCad installation required."""

import json
import os
import subprocess
from unittest.mock import MagicMock, patch

import pytest

from kicad_mcp.tools.schematic_tools import (
    _BLANK_SCHEMATIC,
    _insert_before_closing,
    _read_schematic,
    _write_schematic,
    add_component,
    add_net_label,
    add_power_symbol,
    add_wire,
    create_schematic_project,
    read_schematic,
    run_erc,
)


@pytest.fixture()
def tmp_sch(tmp_path):
    sch = tmp_path / "test.kicad_sch"
    sch.write_text(_BLANK_SCHEMATIC)
    return str(sch)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def test_insert_before_closing_appends_element():
    content = '(kicad_sch\n  (paper "A4")\n)\n'
    result = _insert_before_closing(content, "  (wire)")
    assert "  (wire)" in result
    assert result.rindex(")") > result.index("(wire)")


def test_insert_before_closing_no_paren():
    result = _insert_before_closing("no parens here", "  (wire)")
    assert "(wire)" in result


def test_read_write_roundtrip(tmp_path):
    sch = tmp_path / "rw.kicad_sch"
    _write_schematic(str(sch), _BLANK_SCHEMATIC)
    assert _read_schematic(str(sch)) == _BLANK_SCHEMATIC


# ---------------------------------------------------------------------------
# create_schematic_project
# ---------------------------------------------------------------------------


def test_create_schematic_project(tmp_path):
    result = create_schematic_project(str(tmp_path), "led_blinker")
    assert result["success"] is True
    assert os.path.exists(result["schematic_path"])
    assert os.path.exists(result["project_file"])
    assert result["schematic_path"].endswith(".kicad_sch")


def test_create_schematic_project_creates_valid_schematic(tmp_path):
    result = create_schematic_project(str(tmp_path), "my_proj")
    content = _read_schematic(result["schematic_path"])
    assert "(kicad_sch" in content
    assert "(version" in content


def test_create_schematic_project_creates_valid_pro_file(tmp_path):
    result = create_schematic_project(str(tmp_path), "my_proj")
    with open(result["project_file"]) as f:
        data = json.load(f)
    assert "meta" in data
    assert "schematic" in data


def test_create_schematic_project_idempotent(tmp_path):
    create_schematic_project(str(tmp_path), "proj")
    result = create_schematic_project(str(tmp_path), "proj")
    assert result["success"] is True


# ---------------------------------------------------------------------------
# add_component
# ---------------------------------------------------------------------------


def test_add_component_success(tmp_sch):
    result = add_component(tmp_sch, "Device:R", "R1", "10k", 100.0, 100.0)
    assert result["success"] is True
    assert result["reference"] == "R1"
    content = _read_schematic(tmp_sch)
    assert "Device:R" in content
    assert '"R1"' in content
    assert '"10k"' in content


def test_add_component_missing_schematic(tmp_path):
    result = add_component(str(tmp_path / "missing.kicad_sch"), "Device:C", "C1", "100nF", 0, 0)
    assert result["success"] is False
    assert "not found" in result["error"]


def test_add_multiple_components(tmp_sch):
    add_component(tmp_sch, "Device:R", "R1", "10k", 100, 100)
    add_component(tmp_sch, "Device:C", "C1", "100nF", 200, 100)
    add_component(tmp_sch, "Device:LED", "D1", "RED", 300, 100)
    content = _read_schematic(tmp_sch)
    assert "Device:R" in content
    assert "Device:C" in content
    assert "Device:LED" in content


def test_add_component_with_unit(tmp_sch):
    result = add_component(tmp_sch, "Device:R", "R1", "1k", 50, 50, unit=2)
    assert result["success"] is True
    assert "(unit 2)" in _read_schematic(tmp_sch)


# ---------------------------------------------------------------------------
# add_wire
# ---------------------------------------------------------------------------


def test_add_wire_success(tmp_sch):
    result = add_wire(tmp_sch, 100.0, 100.0, 200.0, 100.0)
    assert result["success"] is True
    assert result["x1"] == 100.0
    assert result["x2"] == 200.0
    assert "(wire" in _read_schematic(tmp_sch)


def test_add_wire_missing_schematic(tmp_path):
    result = add_wire(str(tmp_path / "missing.kicad_sch"), 0, 0, 10, 10)
    assert result["success"] is False


def test_add_wire_vertical(tmp_sch):
    result = add_wire(tmp_sch, 50.0, 50.0, 50.0, 150.0)
    assert result["success"] is True
    assert result["y2"] == 150.0


# ---------------------------------------------------------------------------
# add_power_symbol
# ---------------------------------------------------------------------------


def test_add_power_gnd(tmp_sch):
    result = add_power_symbol(tmp_sch, "GND", 100.0, 200.0)
    assert result["success"] is True
    assert result["lib_id"] == "power:GND"
    assert "power:GND" in _read_schematic(tmp_sch)


def test_add_power_vcc(tmp_sch):
    result = add_power_symbol(tmp_sch, "VCC", 100.0, 50.0)
    assert result["lib_id"] == "power:VCC"


def test_add_power_3v3(tmp_sch):
    result = add_power_symbol(tmp_sch, "+3V3", 150.0, 50.0)
    assert result["lib_id"] == "power:+3V3"


def test_add_power_3v3_alias(tmp_sch):
    result = add_power_symbol(tmp_sch, "+3.3V", 150.0, 50.0)
    assert result["lib_id"] == "power:+3V3"


def test_add_power_unknown_net(tmp_sch):
    result = add_power_symbol(tmp_sch, "VBAT", 100.0, 100.0)
    assert result["success"] is True
    assert result["lib_id"] == "power:VBAT"


def test_add_power_missing_schematic(tmp_path):
    result = add_power_symbol(str(tmp_path / "nope.kicad_sch"), "GND", 0, 0)
    assert result["success"] is False


# ---------------------------------------------------------------------------
# add_net_label
# ---------------------------------------------------------------------------


def test_add_net_label_success(tmp_sch):
    result = add_net_label(tmp_sch, "SDA", 100.0, 100.0)
    assert result["success"] is True
    assert result["net_name"] == "SDA"
    content = _read_schematic(tmp_sch)
    assert '"SDA"' in content
    assert "(label" in content


def test_add_net_label_with_angle(tmp_sch):
    result = add_net_label(tmp_sch, "SCL", 150.0, 100.0, angle=90)
    assert result["success"] is True
    assert "90" in _read_schematic(tmp_sch)


def test_add_net_label_missing_schematic(tmp_path):
    result = add_net_label(str(tmp_path / "nope.kicad_sch"), "TX", 0, 0)
    assert result["success"] is False


# ---------------------------------------------------------------------------
# read_schematic
# ---------------------------------------------------------------------------


def test_read_schematic_success(tmp_sch):
    result = read_schematic(tmp_sch)
    assert result["success"] is True
    assert "(kicad_sch" in result["content"]
    assert "size_bytes" in result["stats"]


def test_read_schematic_counts_elements(tmp_sch):
    add_component(tmp_sch, "Device:R", "R1", "10k", 100, 100)
    add_wire(tmp_sch, 100, 100, 200, 100)
    add_net_label(tmp_sch, "NET1", 200, 100)
    result = read_schematic(tmp_sch)
    assert result["stats"]["wires"] >= 1
    assert result["stats"]["net_labels"] >= 1


def test_read_schematic_missing_file(tmp_path):
    result = read_schematic(str(tmp_path / "nope.kicad_sch"))
    assert result["success"] is False


# ---------------------------------------------------------------------------
# run_erc — mocked (no KiCad required)
# ---------------------------------------------------------------------------


def test_run_erc_no_kicad_cli(tmp_sch):
    with patch("kicad_mcp.tools.schematic_tools._cli_manager") as mock_mgr:
        mock_mgr.find_kicad_cli.return_value = None
        result = run_erc(tmp_sch)
    assert result["success"] is False
    assert "kicad-cli not found" in result["error"]


def test_run_erc_missing_schematic(tmp_path):
    result = run_erc(str(tmp_path / "nope.kicad_sch"))
    assert result["success"] is False


def test_run_erc_with_mocked_cli(tmp_sch):
    fake_report = {"violations": [{"severity": "error", "description": "Pin unconnected"}]}
    report_path = os.path.join(os.path.dirname(tmp_sch), "erc_report.json")

    def fake_run(*args, **kwargs):
        with open(report_path, "w") as f:
            json.dump(fake_report, f)
        mock = MagicMock()
        mock.returncode = 1
        mock.stdout = ""
        mock.stderr = ""
        return mock

    with patch("kicad_mcp.tools.schematic_tools._cli_manager") as mock_mgr:
        mock_mgr.find_kicad_cli.return_value = "/usr/bin/kicad-cli"
        with patch("subprocess.run", side_effect=fake_run):
            result = run_erc(tmp_sch)

    assert result["success"] is True
    assert result["errors"] == 1
    assert len(result["violations"]) == 1


def test_run_erc_subprocess_exception(tmp_sch):
    with patch("kicad_mcp.tools.schematic_tools._cli_manager") as mock_mgr:
        mock_mgr.find_kicad_cli.return_value = "/usr/bin/kicad-cli"
        with patch(
            "subprocess.run", side_effect=subprocess.TimeoutExpired(cmd="kicad-cli", timeout=60)
        ):
            result = run_erc(tmp_sch)
    assert result["success"] is False
    assert "timed out" in result["error"]


def test_run_erc_general_exception(tmp_sch):
    with patch("kicad_mcp.tools.schematic_tools._cli_manager") as mock_mgr:
        mock_mgr.find_kicad_cli.return_value = "/usr/bin/kicad-cli"
        with patch("subprocess.run", side_effect=OSError("permission denied")):
            result = run_erc(tmp_sch)
    assert result["success"] is False
    assert "permission denied" in result["error"]
