"""Tests for virtual component tools."""

import pytest

from kicad_mcp.tools.schematic_tools import _BLANK_SCHEMATIC, _write_schematic
from kicad_mcp.tools.virtual_component_tools import (
    _KNOWN_PARTS,
    _build_symbol_def,
    create_virtual_component,
    list_known_virtual_parts,
)


@pytest.fixture()
def tmp_sch(tmp_path):
    sch = tmp_path / "test.kicad_sch"
    _write_schematic(str(sch), _BLANK_SCHEMATIC.format(uuid="bbbbbbbb-0000-0000-0000-000000000000"))
    return str(sch)


# ---------------------------------------------------------------------------
# list_known_virtual_parts
# ---------------------------------------------------------------------------


def test_list_known_virtual_parts_returns_all():
    result = list_known_virtual_parts()
    assert result["success"] is True
    assert result["count"] == len(_KNOWN_PARTS)
    assert all("name" in p and "pin_count" in p for p in result["parts"])


def test_list_known_virtual_parts_includes_esp32():
    result = list_known_virtual_parts()
    names = [p["name"] for p in result["parts"]]
    assert "ESP32-WROOM-32" in names


def test_list_known_virtual_parts_lib_ids():
    result = list_known_virtual_parts()
    for p in result["parts"]:
        assert p["lib_id"].startswith("custom:")


# ---------------------------------------------------------------------------
# _build_symbol_def
# ---------------------------------------------------------------------------


def test_build_symbol_def_basic():
    pins = [("VCC", "1", "pwr_in"), ("GND", "2", "pwr_in"), ("SDA", "3", "bidirectional")]
    sym = _build_symbol_def("custom:TestIC", "Test IC", pins)
    assert '(symbol "custom:TestIC"' in sym
    assert '"VCC"' in sym
    assert '"GND"' in sym
    assert '"SDA"' in sym


def test_build_symbol_def_contains_rectangle():
    pins = [("A", "1", "input"), ("B", "2", "output")]
    sym = _build_symbol_def("custom:Buf", "Buffer", pins)
    assert "(rectangle" in sym


def test_build_symbol_def_correct_pin_count():
    pins = [("P{}".format(i), str(i), "bidirectional") for i in range(10)]
    sym = _build_symbol_def("custom:Big", "Big IC", pins)
    assert sym.count("(pin ") == 10


# ---------------------------------------------------------------------------
# create_virtual_component — known parts
# ---------------------------------------------------------------------------


def test_create_virtual_component_esp32(tmp_sch):
    result = create_virtual_component(tmp_sch, "ESP32-WROOM-32", "U1", "ESP32-WROOM-32", 100, 100)
    assert result["success"] is True
    assert result["lib_id"] == "custom:ESP32-WROOM-32"
    assert result["is_known_part"] is True
    assert result["pin_count"] == len(_KNOWN_PARTS["ESP32-WROOM-32"]["pins"])


def test_create_virtual_component_bme280(tmp_sch):
    result = create_virtual_component(tmp_sch, "BME280", "U2", "BME280", 150, 100)
    assert result["success"] is True
    assert result["pin_count"] == 6


def test_create_virtual_component_embeds_symbol(tmp_sch):
    create_virtual_component(tmp_sch, "ESP32-WROOM-32", "U1", "ESP32-WROOM-32", 100, 100)
    with open(tmp_sch) as f:
        content = f.read()
    assert 'custom:ESP32-WROOM-32' in content


def test_create_virtual_component_embeds_instance(tmp_sch):
    create_virtual_component(tmp_sch, "BME280", "U1", "BME280", 50, 50)
    with open(tmp_sch) as f:
        content = f.read()
    assert '"U1"' in content
    assert '"BME280"' in content


def test_create_virtual_component_idempotent_symbol(tmp_sch):
    """Adding the same part twice should not duplicate the symbol definition."""
    create_virtual_component(tmp_sch, "BME280", "U1", "BME280", 50, 50)
    create_virtual_component(tmp_sch, "BME280", "U2", "BME280", 100, 50)
    with open(tmp_sch) as f:
        content = f.read()
    # Symbol definition should appear exactly once
    assert content.count('(symbol "custom:BME280"') == 1


# ---------------------------------------------------------------------------
# create_virtual_component — custom pins
# ---------------------------------------------------------------------------


def test_create_virtual_component_custom_pins(tmp_sch):
    pins = [
        {"name": "IN", "number": "1", "type": "input"},
        {"name": "OUT", "number": "2", "type": "output"},
        {"name": "GND", "number": "3", "type": "pwr_in"},
    ]
    result = create_virtual_component(
        tmp_sch, "MyCustomIC", "U1", "MyCustomIC", 100, 100, pins=pins
    )
    assert result["success"] is True
    assert result["pin_count"] == 3
    assert result["is_known_part"] is False


def test_create_virtual_component_unknown_no_pins_fails(tmp_sch):
    result = create_virtual_component(tmp_sch, "UnknownPart99", "U1", "UP99", 100, 100)
    assert result["success"] is False
    assert "pins" in result["error"].lower()


def test_create_virtual_component_missing_schematic(tmp_path):
    result = create_virtual_component(
        str(tmp_path / "nope.kicad_sch"), "BME280", "U1", "BME280", 0, 0
    )
    assert result["success"] is False
    assert "not found" in result["error"]
