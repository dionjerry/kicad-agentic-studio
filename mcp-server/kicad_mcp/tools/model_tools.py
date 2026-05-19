"""3D model fetch tools — AI-driven search, evaluation, download, and PCB linking.

Architecture:
  search_3d_models   → queries KiCad official GitHub + EasyEDA/LCSC + SnapEDA
                       returns rich candidate list for AI evaluation
  download_3d_model  → AI calls this with the chosen URL; validates STEP, saves,
                       links in .kicad_pcb

The AI (Claude / OpenAI / OpenRouter) is the decision layer between the two
tools — it reads every candidate, checks name/package/source confidence, and
only calls download_3d_model with a URL it is confident about.

No hardcoded component→URL mappings. No fallbacks. The AI decides.
"""

import json
import logging
import os
import re
from typing import Any
import urllib.error
import urllib.parse
import urllib.request

from fastmcp import FastMCP

logger = logging.getLogger(__name__)

_TIMEOUT = 12
_MIN_STEP_BYTES = 5_000
_MAX_DOWNLOAD_BYTES = 50 * 1024 * 1024

# ─── KiCad official 3D model repo ────────────────────────────────────────────
# Folders are named by package category. We map query keywords to likely folders
# so we search the right place without fetching the whole repo tree.

_KICAD_REPO = "KiCad/kicad-packages3D"
_KICAD_RAW = "https://raw.githubusercontent.com/KiCad/kicad-packages3D/master"
_KICAD_API = "https://api.github.com/repos/KiCad/kicad-packages3D/contents"

_FOLDER_MAP: dict[str, list[str]] = {
    "arduino": ["Module.3dshapes"],
    "nano": ["Module.3dshapes"],
    "uno": ["Module.3dshapes"],
    "pro mini": ["Module.3dshapes"],
    "module": ["Module.3dshapes"],
    "esp32": ["Module.3dshapes", "RF_Module.3dshapes"],
    "esp8266": ["Module.3dshapes", "RF_Module.3dshapes"],
    "nodemcu": ["Module.3dshapes"],
    "raspberry": ["Module.3dshapes"],
    "stm32": ["Module.3dshapes"],
    "dip": ["Package_DIP.3dshapes"],
    "atmega": ["Package_DIP.3dshapes", "Package_QFP.3dshapes"],
    "attiny": ["Package_DIP.3dshapes", "Package_TO_SOT_THT.3dshapes"],
    "soic": ["Package_SO.3dshapes"],
    "so-8": ["Package_SO.3dshapes"],
    "qfp": ["Package_QFP.3dshapes"],
    "qfn": ["Package_DFN_QFN.3dshapes"],
    "lga": ["Package_LGA.3dshapes"],
    "bga": ["Package_BGA.3dshapes"],
    "to-92": ["Package_TO_SOT_THT.3dshapes"],
    "to92": ["Package_TO_SOT_THT.3dshapes"],
    "to-220": ["Package_TO_SOT_THT.3dshapes"],
    "to220": ["Package_TO_SOT_THT.3dshapes"],
    "sot": ["Package_TO_SOT_SMD.3dshapes", "Package_TO_SOT_THT.3dshapes"],
    "resistor": ["Resistor_THT.3dshapes", "Resistor_SMD.3dshapes"],
    "r_axial": ["Resistor_THT.3dshapes"],
    "capacitor": ["Capacitor_THT.3dshapes", "Capacitor_SMD.3dshapes"],
    "cp_radial": ["Capacitor_THT.3dshapes"],
    "led": ["LED_THT.3dshapes", "LED_SMD.3dshapes"],
    "crystal": ["Crystal.3dshapes"],
    "xtal": ["Crystal.3dshapes"],
    "connector": [
        "Connector_PinHeader_2.54mm.3dshapes",
        "Connector.3dshapes",
        "Connector_JST.3dshapes",
    ],
    "pinheader": ["Connector_PinHeader_2.54mm.3dshapes", "Connector_PinHeader_2.00mm.3dshapes"],
    "jst": ["Connector_JST.3dshapes"],
    "usb": ["Connector_USB.3dshapes"],
    "barrel": ["Connector_BarrelJack.3dshapes"],
    "battery": ["Battery.3dshapes"],
    "switch": ["Button_Switch_THT.3dshapes", "Button_Switch_SMD.3dshapes"],
    "button": ["Button_Switch_THT.3dshapes", "Button_Switch_SMD.3dshapes"],
    "relay": ["Relay_THT.3dshapes", "Relay_SMD.3dshapes"],
    "fuse": ["Fuse.3dshapes"],
    "sensor": ["Sensor.3dshapes"],
    "display": ["Display.3dshapes", "Display_7Segment.3dshapes"],
    "oled": ["Display.3dshapes"],
    "inductor": ["Inductor_THT.3dshapes", "Inductor_SMD.3dshapes"],
    "transformer": ["Transformer_THT.3dshapes"],
    "diode": ["Diode_THT.3dshapes", "Diode_SMD.3dshapes"],
    "transistor": ["Package_TO_SOT_THT.3dshapes"],
    "mosfet": ["Package_TO_SOT_THT.3dshapes", "Package_TO_SOT_SMD.3dshapes"],
    "opamp": ["Package_SO.3dshapes", "Package_DIP.3dshapes"],
    "rf": ["RF_Module.3dshapes", "RF_Antenna.3dshapes"],
    "antenna": ["RF_Antenna.3dshapes"],
    "potentiometer": ["Potentiometer_THT.3dshapes", "Potentiometer_SMD.3dshapes"],
    "buzzer": ["Buzzer_Beeper.3dshapes"],
    "heatsink": ["Heatsink.3dshapes"],
    "terminal": ["TerminalBlock_Phoenix.3dshapes", "TerminalBlock_Altech.3dshapes"],
}

# In-process cache: folder → list of file dicts
_folder_cache: dict[str, list[dict[str, Any]]] = {}


def _github_get(url: str) -> Any:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "KiCad-Agentic-Studio/1.0 (github.com/dionjerry/kicad-agentic-studio)",
            "Accept": "application/vnd.github+json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=_TIMEOUT) as r:
            return json.loads(r.read())
    except Exception as e:
        logger.debug("GitHub GET %s: %s", url, e)
        return None


def _list_folder(folder: str) -> list[dict[str, Any]]:
    if folder in _folder_cache:
        return _folder_cache[folder]
    data = _github_get(f"{_KICAD_API}/{folder}")
    if not isinstance(data, list):
        return []
    files = [f for f in data if f.get("type") == "file"]
    _folder_cache[folder] = files
    return files


def _score_filename(filename: str, query_tokens: list[str]) -> float:
    """Return 0–1 match score between a filename and query tokens."""
    name = filename.lower().replace("_", " ").replace("-", " ").replace(".", " ")
    matched = sum(1 for t in query_tokens if t in name)
    return matched / max(len(query_tokens), 1)


def _search_kicad_github(query: str) -> list[dict[str, Any]]:
    """Search KiCad's official 3D model GitHub repo by smart folder mapping."""
    q_lower = query.lower()
    query_tokens = [t for t in re.split(r"[\s\-_]+", q_lower) if len(t) > 1]

    # Determine which folders to search
    folders_to_search: list[str] = []
    for keyword, folders in _FOLDER_MAP.items():
        if keyword in q_lower:
            for f in folders:
                if f not in folders_to_search:
                    folders_to_search.append(f)

    # Default to Module.3dshapes + Package_DIP if nothing matched
    if not folders_to_search:
        folders_to_search = ["Module.3dshapes", "Package_DIP.3dshapes"]

    candidates: list[dict[str, Any]] = []

    for folder in folders_to_search:
        files = _list_folder(folder)
        for f in files:
            name = f.get("name", "")
            if not name.lower().endswith((".step", ".stp")):
                continue
            score = _score_filename(name, query_tokens)
            if score == 0 and len(query_tokens) > 0:
                continue  # skip files with zero token overlap
            candidates.append(
                {
                    "source": "KiCad Official Library",
                    "folder": folder,
                    "name": name,
                    "description": f"Official KiCad 3D model — {folder}",
                    "manufacturer": "KiCad",
                    "lcsc_id": "",
                    "package": folder.replace(".3dshapes", ""),
                    "url": f["download_url"],
                    "file_format": "step",
                    "match_score": round(score, 2),
                    "confidence_hint": "High — official KiCad model, guaranteed to work",
                }
            )

    # Sort by match score descending
    candidates.sort(key=lambda c: c["match_score"], reverse=True)
    return candidates[:20]


def _get_json_url(url: str) -> dict | None:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=_TIMEOUT) as r:
            return json.loads(r.read())
    except Exception as e:
        logger.debug("GET %s: %s", url, e)
        return None


def _search_easyeda(query: str) -> list[dict[str, Any]]:
    data = _get_json_url(
        "https://easyeda.com/api/products/search?"
        + urllib.parse.urlencode({"wd": query, "pg": 1, "pageSize": 15})
    )
    if not data:
        return []
    candidates = []
    for item in data.get("result", {}).get("productList", []):
        pkg = item.get("packageDetail") or {}
        model = pkg.get("3DModel") or {}
        dl = model.get("download") or model.get("url") or ""
        if not dl:
            continue
        candidates.append(
            {
                "source": "EasyEDA/LCSC",
                "name": item.get("title", ""),
                "description": item.get("description", ""),
                "manufacturer": item.get("manufacturer", ""),
                "lcsc_id": item.get("lcscPartCode", ""),
                "package": pkg.get("packageName", ""),
                "url": dl,
                "file_format": "step",
                "match_score": 0.5,
                "confidence_hint": "High — manufacturer-verified model from LCSC",
            }
        )
    return candidates


def _search_snapeda(query: str) -> list[dict[str, Any]]:
    data = _get_json_url(
        "https://www.snapeda.com/api/v1/parts/search/?"
        + urllib.parse.urlencode({"q": query, "has_3d": "true", "limit": 8})
    )
    if not data:
        return []
    candidates = []
    for item in data.get("results", []):
        url = item.get("step_url") or item.get("3d_model_url") or ""
        if not url:
            continue
        mfr = item.get("manufacturer", "")
        if isinstance(mfr, dict):
            mfr = mfr.get("name", "")
        candidates.append(
            {
                "source": "SnapEDA",
                "name": item.get("name", ""),
                "description": item.get("description", ""),
                "manufacturer": mfr,
                "lcsc_id": "",
                "package": item.get("package", ""),
                "url": url,
                "file_format": "step",
                "match_score": 0.4,
                "confidence_hint": "Medium — community-contributed, verify before use",
            }
        )
    return candidates


# ─── Validation ───────────────────────────────────────────────────────────────


def _validate_step(content: bytes) -> tuple[bool, str]:
    if len(content) < _MIN_STEP_BYTES:
        return False, f"File too small ({len(content):,} bytes) — likely an error page or empty"
    head = content[:512].decode("utf-8", errors="ignore").lower()
    if "<html" in head or "<!doctype" in head:
        return False, "Response is HTML — login wall, 404, or redirect"
    if "ISO-10303-21" not in content[:1024].decode("utf-8", errors="ignore").upper():
        return False, "Missing ISO-10303-21 header — not a valid STEP file"
    return True, f"Valid STEP ({len(content):,} bytes)"


# ─── PCB linker ───────────────────────────────────────────────────────────────


def _link_model_in_pcb(pcb_path: str, reference: str, model_abs_path: str) -> tuple[bool, str]:
    try:
        with open(pcb_path) as f:
            content = f.read()

        project_dir = os.path.dirname(os.path.abspath(pcb_path))
        rel = os.path.relpath(model_abs_path, project_dir).replace(os.sep, "/")
        kicad_path = f"${{KIPRJMOD}}/{rel}"

        model_block = (
            f'\n    (model "{kicad_path}"\n'
            f"      (offset (xyz 0 0 0))\n"
            f"      (scale (xyz 1 1 1))\n"
            f"      (rotate (xyz 0 0 0))\n"
            f"    )"
        )

        marker = f'"Reference" "{reference}"'
        idx = content.find(marker)
        if idx == -1:
            return False, f"Reference {reference} not found in PCB"

        fp_start = content.rfind("(footprint", 0, idx)
        if fp_start == -1:
            return False, "Could not locate enclosing footprint block"

        depth, fp_end = 0, -1
        for i in range(fp_start, len(content)):
            if content[i] == "(":
                depth += 1
            elif content[i] == ")":
                depth -= 1
                if depth == 0:
                    fp_end = i
                    break

        if fp_end == -1:
            return False, "Footprint block has unbalanced parentheses"

        fp_block = content[fp_start : fp_end + 1]
        fp_clean = re.sub(r'\s*\(model\s+"[^"]*"(?:\s*\([^)]*\))*\s*\)', "", fp_block)
        new_fp = fp_clean[:-1] + model_block + "\n  )"
        new_content = content[:fp_start] + new_fp + content[fp_end + 1 :]

        with open(pcb_path, "w") as f:
            f.write(new_content)

        return True, f"Linked {kicad_path} → {reference}"

    except Exception as e:
        return False, f"PCB link error: {e}"


# ─── MCP tools ────────────────────────────────────────────────────────────────


def register_model_tools(mcp: FastMCP) -> None:
    @mcp.tool()
    def search_3d_models(
        component_name: str,
        keywords: str = "",
    ) -> dict[str, Any]:
        """Search for STEP 3D model files from KiCad's official library, EasyEDA, and SnapEDA.

        Returns a ranked list of candidates. YOU (the AI) must evaluate every
        candidate before calling download_3d_model:
          - Check name and package match what was placed in the schematic
          - Prefer KiCad Official Library (highest confidence, guaranteed to work)
          - Check match_score — higher is better
          - For KiCad models, the folder name tells you the package family
          - EasyEDA/LCSC models are manufacturer-verified
          - SnapEDA models are community-contributed — verify carefully
          - Never download a URL if you are not confident it is the right part

        Works with Claude, OpenAI, and OpenRouter — no API key needed for search.

        Args:
            component_name: What to search for, e.g. "Arduino Nano", "ATmega328P-PU", "DIP-28".
            keywords: Extra terms to narrow down, e.g. "through-hole", "SMD", "2.54mm".
        """
        query = f"{component_name} {keywords}".strip()
        logger.info("Searching 3D models: %s", query)

        kicad = _search_kicad_github(query)
        easyeda = _search_easyeda(query)
        snapeda = _search_snapeda(query)

        all_candidates = kicad + easyeda + snapeda

        return {
            "success": True,
            "query": query,
            "total": len(all_candidates),
            "sources": {
                "kicad_official": len(kicad),
                "easyeda_lcsc": len(easyeda),
                "snapeda": len(snapeda),
            },
            "candidates": all_candidates,
            "ai_instruction": (
                "Read every candidate. Pick the one whose name/package best matches "
                "the component you placed. Prefer KiCad Official Library. "
                "Only call download_3d_model once you are confident — wrong models "
                "will appear broken in the 3D render."
            ),
        }

    @mcp.tool()
    def download_3d_model(
        url: str,
        project_path: str,
        reference: str,
        filename: str = "",
    ) -> dict[str, Any]:
        """Download a STEP model, validate it is a real STEP file, save it, and link it in the PCB.

        Refuses to save HTML pages, files without a valid ISO-10303-21 STEP header,
        or files smaller than 5 KB. If validation fails, pick a different candidate.

        Args:
            url: Direct download URL chosen from search_3d_models candidates.
            project_path: Absolute path to the KiCad project directory.
            reference: Component reference in the PCB (e.g. "U1", "SW1", "BT1").
            filename: Filename to save as (default: derived from URL). Include .step extension.
        """
        project_path = os.path.expanduser(project_path)
        models_dir = os.path.join(project_path, "3d_models")
        os.makedirs(models_dir, exist_ok=True)

        if not filename:
            filename = urllib.parse.unquote(url.split("/")[-1].split("?")[0])
            if not filename.lower().endswith((".step", ".stp")):
                filename += ".step"

        save_path = os.path.join(models_dir, filename)

        # Download
        logger.info("Downloading: %s", url)
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "KiCad-Agentic-Studio/1.0", "Accept": "*/*"},
        )
        try:
            with urllib.request.urlopen(req, timeout=_TIMEOUT) as r:  # nosec B310
                content = r.read(_MAX_DOWNLOAD_BYTES)
        except Exception as e:
            return {
                "success": False,
                "error": f"Download failed: {e}. Try a different candidate URL.",
            }

        # Validate
        valid, reason = _validate_step(content)
        if not valid:
            return {
                "success": False,
                "error": f"Validation failed: {reason}",
                "url": url,
                "bytes_received": len(content),
                "preview": content[:300].decode("utf-8", errors="replace"),
                "action": "Pick a different candidate from search_3d_models.",
            }

        # Save
        with open(save_path, "wb") as f:
            f.write(content)

        # Link in PCB
        project_name = os.path.basename(project_path.rstrip("/"))
        pcb_path = os.path.join(project_path, f"{project_name}.kicad_pcb")
        pcb_linked, link_msg = False, "PCB file not found — model saved but not linked yet"

        if os.path.exists(pcb_path):
            pcb_linked, link_msg = _link_model_in_pcb(pcb_path, reference, save_path)

        return {
            "success": True,
            "saved_to": save_path,
            "size_bytes": len(content),
            "validation": reason,
            "pcb_linked": pcb_linked,
            "pcb_message": link_msg,
            "next_step": "Call ensure_3d_render to re-render with the new model."
            if pcb_linked
            else link_msg,
        }
