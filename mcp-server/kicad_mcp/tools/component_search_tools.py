"""Component search tools — query LCSC/JLCPCB for real part numbers and stock."""

import contextlib
import json
import logging
from typing import Any
import urllib.error
import urllib.parse
import urllib.request

from fastmcp import FastMCP

logger = logging.getLogger(__name__)

_LCSC_SEARCH_URL = "https://wmsc.lcsc.com/ftps/wm/product/search"
_LCSC_DETAIL_URL = "https://wmsc.lcsc.com/ftps/wm/product/detail"

_REQUEST_TIMEOUT = 10  # seconds

# Common component type keywords for smarter searches
_COMPONENT_ALIASES: dict[str, list[str]] = {
    "resistor": ["res", "resistor", "R"],
    "capacitor": ["cap", "capacitor", "C"],
    "led": ["LED", "light emitting diode"],
    "transistor": ["NPN", "PNP", "MOSFET", "BJT"],
    "mcu": ["microcontroller", "MCU", "ESP32", "STM32", "ATmega"],
    "sensor": ["sensor", "IMU", "temperature", "humidity", "pressure"],
    "regulator": ["LDO", "regulator", "voltage regulator"],
    "crystal": ["crystal", "oscillator", "XTAL"],
    "connector": ["connector", "header", "JST", "USB"],
    "diode": ["diode", "schottky", "zener"],
}


def _lcsc_request(url: str, params: dict[str, Any]) -> dict[str, Any] | None:
    """Make a GET request to LCSC API and return parsed JSON."""
    full_url = url + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(
        full_url,
        headers={
            "User-Agent": "Mozilla/5.0 KiCadAgenticStudio/1.0",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=_REQUEST_TIMEOUT) as resp:  # nosec B310 — URL is always https:// (constructed from _LCSC_*_URL constants)
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        logger.warning(f"LCSC API HTTP error {e.code}: {e.reason}")
        return None
    except urllib.error.URLError as e:
        logger.warning(f"LCSC API connection error: {e.reason}")
        return None
    except Exception as e:
        logger.warning(f"LCSC API error: {e}")
        return None


def _format_part(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalise a raw LCSC part record into a clean dict."""
    stock = raw.get("stockNumber", raw.get("stock", 0))
    price_list = raw.get("productPriceList", [])
    prices = []
    for p in price_list:
        with contextlib.suppress(TypeError, ValueError):
            prices.append(
                {
                    "qty": p.get("ladder", p.get("startNumber", 1)),
                    "usd": round(float(p.get("usdPrice", p.get("price", 0))), 4),
                }
            )

    return {
        "lcsc_part": raw.get("productCode", raw.get("lcscGoodsCode", "")),
        "mfr_part": raw.get("productModel", raw.get("mfrNumber", "")),
        "manufacturer": raw.get("brandNameEn", raw.get("manufacturer", "")),
        "description": raw.get("productIntroEn", raw.get("description", ""))[:120],
        "package": raw.get("encapStandard", raw.get("package", "")),
        "stock": stock,
        "in_stock": stock > 0,
        "prices_usd": prices,
        "jlcpcb_basic": raw.get("isHot", False),
        "datasheet_url": raw.get("pdfUrl", raw.get("datasheet", "")),
    }


def search_lcsc(
    query: str,
    max_results: int = 10,
    in_stock_only: bool = True,
) -> dict[str, Any]:
    """Search LCSC/JLCPCB component database for real parts.

    Args:
        query: Search query — part number, description, or keyword.
               Examples: "10k resistor 0402", "ESP32-WROOM-32", "100nF 0603 X7R"
        max_results: Maximum number of results (1–50).
        in_stock_only: If True, filter out out-of-stock parts.

    Returns:
        Dict with success, query, results list, total_found.
    """
    if not query or not query.strip():
        return {"success": False, "error": "Query cannot be empty"}

    max_results = max(1, min(50, max_results))

    data = _lcsc_request(
        _LCSC_SEARCH_URL,
        {
            "keyword": query.strip(),
            "currentPage": 1,
            "pageSize": max_results * 2,  # fetch extra to allow stock filtering
        },
    )

    if data is None:
        return {
            "success": False,
            "error": (
                "Could not reach LCSC API. Check internet connection. "
                "Component sourcing requires internet access."
            ),
        }

    # Navigate LCSC response structure
    result_data = data.get("result", data) if isinstance(data.get("result"), dict) else data
    product_list = (
        result_data.get("productSearchResultVO", {}).get("productList", [])
        or result_data.get("tipProductDetailUrlList", [])
        or result_data.get("list", [])
        or []
    )

    if not product_list and "data" in data:
        product_list = data["data"].get("list", []) or data["data"].get("productList", []) or []

    parts = [_format_part(p) for p in product_list]

    if in_stock_only:
        parts = [p for p in parts if p["in_stock"]]

    parts = parts[:max_results]

    return {
        "success": True,
        "query": query,
        "results": parts,
        "total_found": len(parts),
        "note": "Prices and stock are live from LCSC. Verify before ordering.",
    }


def get_lcsc_part_detail(lcsc_part_number: str) -> dict[str, Any]:
    """Get detailed information for a specific LCSC part number.

    Args:
        lcsc_part_number: LCSC part number (e.g. "C14586", "C2040").

    Returns:
        Dict with success, part details including full price breaks, datasheet link.
    """
    if not lcsc_part_number or not lcsc_part_number.strip():
        return {"success": False, "error": "Part number cannot be empty"}

    pn = lcsc_part_number.strip().upper()

    data = _lcsc_request(_LCSC_DETAIL_URL, {"productCode": pn})

    if data is None:
        return {
            "success": False,
            "error": f"Could not fetch details for {pn}. Check internet connection.",
        }

    result = data.get("result", data)
    if isinstance(result, dict) and "productDetailUrl" in result:
        # Redirect response — follow it
        result = result

    product = result.get("productDetailVO", result)

    if not product:
        return {"success": False, "error": f"Part {pn} not found on LCSC"}

    formatted = _format_part(product)
    formatted["lcsc_url"] = f"https://www.lcsc.com/product-detail/{pn}"

    return {"success": True, "part": formatted}


def generate_bom(
    schematic_path: str,
    search_lcsc_parts: bool = True,
) -> dict[str, Any]:
    """Generate a Bill of Materials from a .kicad_sch file.

    Parses all components and optionally searches LCSC for real part numbers.

    Args:
        schematic_path: Absolute path to the .kicad_sch file.
        search_lcsc_parts: If True, search LCSC for each component.

    Returns:
        Dict with success, bom list, total_parts, estimated_cost_usd.
    """
    import os
    import re

    if not os.path.exists(schematic_path):
        return {"success": False, "error": f"Schematic not found: {schematic_path}"}

    with open(schematic_path) as f:
        content = f.read()

    # Extract all component instances (same parser as simulation_tools)
    components: list[dict[str, Any]] = []
    for m in re.finditer(r"\(symbol\s*\(lib_id", content):
        start = m.start()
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
        fp_m = re.search(r'\(property\s+"Footprint"\s+"([^"]*)"', block)

        if lib_id_m and ref_m and val_m:
            ref = ref_m.group(1)
            if not ref.startswith("#"):
                components.append(
                    {
                        "reference": ref,
                        "lib_id": lib_id_m.group(1),
                        "value": val_m.group(1),
                        "footprint": fp_m.group(1) if fp_m else "",
                    }
                )

    if not components:
        return {"success": False, "error": "No components found in schematic"}

    bom_entries: list[dict[str, Any]] = []
    total_cost = 0.0

    for comp in components:
        entry: dict[str, Any] = {
            "reference": comp["reference"],
            "value": comp["value"],
            "lib_id": comp["lib_id"],
            "footprint": comp["footprint"],
            "lcsc_part": None,
            "price_usd": None,
            "in_stock": None,
            "datasheet": None,
        }

        if search_lcsc_parts:
            # Build a good search query from value + lib_id hints
            lib_name = comp["lib_id"].split(":")[-1]
            search_q = f"{comp['value']} {lib_name}".strip()

            result = search_lcsc(search_q, max_results=1, in_stock_only=True)
            if result["success"] and result["results"]:
                part = result["results"][0]
                entry["lcsc_part"] = part["lcsc_part"]
                entry["price_usd"] = part["prices_usd"][0]["usd"] if part["prices_usd"] else None
                entry["in_stock"] = part["in_stock"]
                entry["datasheet"] = part["datasheet_url"]
                entry["lcsc_url"] = f"https://www.lcsc.com/product-detail/{part['lcsc_part']}"
                if entry["price_usd"]:
                    total_cost += entry["price_usd"]

        bom_entries.append(entry)

    return {
        "success": True,
        "bom": bom_entries,
        "total_parts": len(bom_entries),
        "estimated_cost_usd": round(total_cost, 4) if search_lcsc_parts else None,
        "note": "Costs are per-unit at qty 1. Verify stock before ordering.",
    }


def register_component_search_tools(mcp: FastMCP) -> None:
    """Register component search tools with the MCP server."""
    mcp.tool()(search_lcsc)
    mcp.tool()(get_lcsc_part_detail)
    mcp.tool()(generate_bom)
    logger.info(
        "Registered component search tools: search_lcsc, get_lcsc_part_detail, generate_bom"
    )
