"""Tests for component search tools — network calls mocked."""

import json
from io import BytesIO
from unittest.mock import MagicMock, patch

import pytest

from kicad_mcp.tools.component_search_tools import (
    _format_part,
    generate_bom,
    get_lcsc_part_detail,
    search_lcsc,
)
from kicad_mcp.tools.schematic_tools import (
    _BLANK_SCHEMATIC,
    _write_schematic,
    add_component,
    add_power_symbol,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


FAKE_PART = {
    "productCode": "C14586",
    "productModel": "100nF-0402",
    "brandNameEn": "YAGEO",
    "productIntroEn": "100nF 50V X7R 0402 capacitor",
    "encapStandard": "0402",
    "stockNumber": 50000,
    "isHot": True,
    "pdfUrl": "https://example.com/ds.pdf",
    "productPriceList": [
        {"ladder": 100, "usdPrice": "0.0050"},
        {"ladder": 1000, "usdPrice": "0.0030"},
    ],
}

FAKE_SEARCH_RESPONSE = {
    "result": {
        "productSearchResultVO": {
            "productList": [FAKE_PART]
        }
    }
}


def _make_mock_response(data: dict):
    encoded = json.dumps(data).encode()
    mock_resp = MagicMock()
    mock_resp.read.return_value = encoded
    mock_resp.__enter__ = lambda s: s
    mock_resp.__exit__ = MagicMock(return_value=False)
    return mock_resp


@pytest.fixture()
def tmp_sch(tmp_path):
    sch = tmp_path / "test.kicad_sch"
    _write_schematic(str(sch), _BLANK_SCHEMATIC.format(uuid="cccccccc-0000-0000-0000-000000000000"))
    add_component(str(sch), "Device:R", "R1", "330", 100, 100)
    add_component(str(sch), "Device:LED", "D1", "RED", 150, 100)
    add_power_symbol(str(sch), "GND", 200, 150)
    return str(sch)


# ---------------------------------------------------------------------------
# _format_part
# ---------------------------------------------------------------------------


def test_format_part_basic():
    formatted = _format_part(FAKE_PART)
    assert formatted["lcsc_part"] == "C14586"
    assert formatted["manufacturer"] == "YAGEO"
    assert formatted["stock"] == 50000
    assert formatted["in_stock"] is True
    assert len(formatted["prices_usd"]) == 2
    assert formatted["prices_usd"][0]["usd"] == pytest.approx(0.005)


def test_format_part_out_of_stock():
    part = {**FAKE_PART, "stockNumber": 0}
    formatted = _format_part(part)
    assert formatted["in_stock"] is False


def test_format_part_truncates_description():
    part = {**FAKE_PART, "productIntroEn": "x" * 200}
    formatted = _format_part(part)
    assert len(formatted["description"]) <= 120


# ---------------------------------------------------------------------------
# search_lcsc
# ---------------------------------------------------------------------------


def test_search_lcsc_empty_query():
    result = search_lcsc("")
    assert result["success"] is False
    assert "empty" in result["error"].lower()


def test_search_lcsc_mocked():
    with patch("urllib.request.urlopen", return_value=_make_mock_response(FAKE_SEARCH_RESPONSE)):
        result = search_lcsc("100nF 0402")
    assert result["success"] is True
    assert result["total_found"] == 1
    assert result["results"][0]["lcsc_part"] == "C14586"


def test_search_lcsc_network_error():
    import urllib.error
    with patch("urllib.request.urlopen", side_effect=urllib.error.URLError("timeout")):
        result = search_lcsc("10k")
    assert result["success"] is False
    assert "internet" in result["error"].lower() or "LCSC" in result["error"]


def test_search_lcsc_filters_out_of_stock():
    out_of_stock = {**FAKE_PART, "stockNumber": 0}
    response = {"result": {"productSearchResultVO": {"productList": [out_of_stock]}}}
    with patch("urllib.request.urlopen", return_value=_make_mock_response(response)):
        result = search_lcsc("100nF", in_stock_only=True)
    assert result["total_found"] == 0


def test_search_lcsc_includes_out_of_stock_when_flag_false():
    out_of_stock = {**FAKE_PART, "stockNumber": 0}
    response = {"result": {"productSearchResultVO": {"productList": [out_of_stock]}}}
    with patch("urllib.request.urlopen", return_value=_make_mock_response(response)):
        result = search_lcsc("100nF", in_stock_only=False)
    assert result["total_found"] == 1


def test_search_lcsc_max_results_clamped():
    parts = [FAKE_PART] * 10
    response = {"result": {"productSearchResultVO": {"productList": parts}}}
    with patch("urllib.request.urlopen", return_value=_make_mock_response(response)):
        result = search_lcsc("cap", max_results=3, in_stock_only=False)
    assert result["total_found"] <= 3


# ---------------------------------------------------------------------------
# get_lcsc_part_detail
# ---------------------------------------------------------------------------


def test_get_lcsc_part_detail_empty():
    result = get_lcsc_part_detail("")
    assert result["success"] is False


def test_get_lcsc_part_detail_mocked():
    response = {"result": {"productDetailVO": FAKE_PART}}
    with patch("urllib.request.urlopen", return_value=_make_mock_response(response)):
        result = get_lcsc_part_detail("C14586")
    assert result["success"] is True
    assert result["part"]["lcsc_part"] == "C14586"
    assert "lcsc_url" in result["part"]


def test_get_lcsc_part_detail_not_found():
    response = {"result": {"productDetailVO": None}}
    with patch("urllib.request.urlopen", return_value=_make_mock_response(response)):
        result = get_lcsc_part_detail("C999999")
    assert result["success"] is False


# ---------------------------------------------------------------------------
# generate_bom
# ---------------------------------------------------------------------------


def test_generate_bom_missing_schematic(tmp_path):
    result = generate_bom(str(tmp_path / "nope.kicad_sch"))
    assert result["success"] is False


def test_generate_bom_no_search(tmp_sch):
    result = generate_bom(tmp_sch, search_lcsc_parts=False)
    assert result["success"] is True
    assert result["total_parts"] >= 2
    refs = [e["reference"] for e in result["bom"]]
    assert "R1" in refs
    assert "D1" in refs
    assert result["estimated_cost_usd"] is None


def test_generate_bom_with_search(tmp_sch):
    with patch(
        "kicad_mcp.tools.component_search_tools.search_lcsc",
        return_value={
            "success": True,
            "results": [
                {
                    "lcsc_part": "C14586",
                    "prices_usd": [{"qty": 1, "usd": 0.05}],
                    "in_stock": True,
                    "datasheet_url": "https://example.com",
                }
            ],
            "total_found": 1,
        },
    ):
        result = generate_bom(tmp_sch, search_lcsc_parts=True)
    assert result["success"] is True
    assert result["estimated_cost_usd"] is not None
    assert result["estimated_cost_usd"] > 0
