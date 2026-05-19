"""3D model fetch tools — AI-driven search, evaluation, download, and PCB linking.

Architecture:
  search_3d_models   → queries multiple sources:
                         1. Bundled catalog (offline, always works — verified paths)
                         2. GitHub API tree cache (disk-cached 24h, 1 API call per repo/day)
                         3. jsDelivr listing for supported repos (no rate limit)
                         4. EasyEDA/LCSC API
                         5. SnapEDA API
                       Returns rich candidate list for AI evaluation.
  download_3d_model  → AI calls this with the chosen URL; validates STEP/X3D/WRL,
                       saves, links in .kicad_pcb

Download URLs use jsDelivr CDN (cdn.jsdelivr.net) — global CDN, no rate limits,
same content as raw.githubusercontent.com but reliably cached.

The AI (Claude / OpenAI / OpenRouter) is the decision layer — it reads every
candidate and only calls download_3d_model with a URL it is confident about.
"""

import json
import logging
import os
from pathlib import Path
import re
import time
from typing import Any
import urllib.error
import urllib.parse
import urllib.request

from fastmcp import FastMCP

from kicad_mcp.tools.model_catalog import (
    get_g200kg_catalog,
    get_kicad_catalog,
    get_sparkfun_catalog,
)

logger = logging.getLogger(__name__)

_TIMEOUT = 12
_MIN_STEP_BYTES = 5_000
_MIN_X3D_BYTES = 500
_MIN_WRL_BYTES = 500
_MAX_DOWNLOAD_BYTES = 50 * 1024 * 1024
_CACHE_TTL = 86_400  # 24 hours

_CACHE_DIR = Path.home() / ".kicad-agentic-studio" / "3d_model_cache"

_MODEL_EXTENSIONS = (".step", ".stp", ".x3d", ".wrl")


def _is_model_file(name: str) -> bool:
    return name.lower().endswith(_MODEL_EXTENSIONS)


def _file_format(name: str) -> str:
    ext = os.path.splitext(name.lower())[1]
    return {".step": "step", ".stp": "step", ".x3d": "x3d", ".wrl": "wrl"}.get(ext, "step")


# ─── Cache ────────────────────────────────────────────────────────────────────

_mem_cache: dict[str, Any] = {}


def _cache_file(key: str) -> Path:
    safe = re.sub(r"[^a-zA-Z0-9_-]", "_", key)[:80]
    return _CACHE_DIR / f"{safe}.json"


def _load_cache(key: str) -> Any | None:
    if key in _mem_cache:
        return _mem_cache[key]
    f = _cache_file(key)
    if not f.exists():
        return None
    try:
        data = json.loads(f.read_text())
        if time.time() - data.get("ts", 0) < _CACHE_TTL:
            _mem_cache[key] = data["value"]
            return data["value"]
    except Exception:
        pass
    return None


def _save_cache(key: str, value: Any) -> None:
    _mem_cache[key] = value
    try:
        _CACHE_DIR.mkdir(parents=True, exist_ok=True)
        _cache_file(key).write_text(json.dumps({"ts": time.time(), "value": value}))
    except Exception:
        pass


# ─── GitHub API (augments bundled catalog when available) ─────────────────────


def _github_get(url: str) -> tuple[Any, str | None]:
    headers: dict[str, str] = {
        "User-Agent": "KiCad-Agentic-Studio/1.0 (github.com/dionjerry/kicad-agentic-studio)",
        "Accept": "application/vnd.github+json",
    }
    token = os.environ.get("GITHUB_TOKEN", "")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=_TIMEOUT) as r:  # nosec B310 — always https://
            return json.loads(r.read()), None
    except urllib.error.HTTPError as e:
        if e.code == 403:
            return None, "github_rate_limited"
        return None, f"http_{e.code}"
    except Exception as e:
        logger.debug("GitHub GET %s: %s", url, e)
        return None, "network_error"


def _get_repo_tree(owner_repo: str, branch: str) -> tuple[dict[str, str], str | None]:
    """Fetch the full repo tree as {path: cdn_download_url}.

    Uses GitHub's git/trees?recursive=1 endpoint (1 API call per day per repo).
    Caches result to disk for 24 hours. Returns empty dict on rate limit.
    """
    key = f"tree_{owner_repo}_{branch}"
    cached = _load_cache(key)
    if cached is not None:
        return cached, None

    url = f"https://api.github.com/repos/{owner_repo}/git/trees/{branch}?recursive=1"
    data, err = _github_get(url)
    if data is None:
        return {}, err

    tree: dict[str, str] = {}
    for item in data.get("tree", []):
        if item.get("type") == "blob":
            path = item["path"]
            cdn_url = (
                f"https://cdn.jsdelivr.net/gh/{owner_repo}@{branch}/"
                + urllib.parse.quote(path)
            )
            tree[path] = cdn_url

    if tree:
        _save_cache(key, tree)

    return tree, None


# ─── jsDelivr listing (no rate limit, works for small repos like g200kg) ──────


def _get_json_url(url: str) -> Any:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "KiCad-Agentic-Studio/1.0", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=_TIMEOUT) as r:  # nosec B310 — always https://
            return json.loads(r.read())
    except Exception as e:
        logger.debug("GET %s: %s", url, e)
        return None


def _walk_jsdelivr_files(items: list, prefix: str = "") -> list[tuple[str, str]]:
    result = []
    for item in items:
        name = item.get("name", "")
        path = f"{prefix}/{name}" if prefix else name
        if item.get("type") == "directory":
            result.extend(_walk_jsdelivr_files(item.get("files", []), path))
        else:
            result.append((path, name))
    return result


def _get_jsdelivr_tree(owner_repo: str, branch: str) -> dict[str, str]:
    """List all files in a repo via jsDelivr (no rate limit). Returns {path: cdn_url}."""
    key = f"jsdelivr_{owner_repo}_{branch}"
    cached = _load_cache(key)
    if cached is not None:
        return cached

    data = _get_json_url(
        f"https://data.jsdelivr.com/v1/packages/gh/{owner_repo}@{branch}"
    )
    if not data or "files" not in data:
        return {}

    files = _walk_jsdelivr_files(data["files"])
    tree = {}
    for path, _name in files:
        cdn_url = f"https://cdn.jsdelivr.net/gh/{owner_repo}@{branch}/{urllib.parse.quote(path)}"
        tree[path] = cdn_url

    if tree:
        _save_cache(key, tree)
    return tree


# ─── Token scoring ─────────────────────────────────────────────────────────────


def _tokenize(text: str) -> list[str]:
    return [t for t in re.split(r"[\s\-_/\.\(\)]+", text.lower()) if len(t) > 1]


def _score(path: str, description: str, query_tokens: list[str]) -> float:
    filename = path.split("/")[-1]
    filename_tokens = _tokenize(filename)
    desc_tokens = _tokenize(description)
    path_tokens = _tokenize(path)

    matched = 0.0
    for qt in query_tokens:
        if any(qt == ft or qt in ft or ft in qt for ft in filename_tokens):
            matched += 1.0
        elif any(qt == dt or qt in dt or dt in qt for dt in desc_tokens):
            matched += 0.8
        elif any(qt in pt or pt in qt for pt in path_tokens):
            matched += 0.5

    return matched / max(len(query_tokens), 1)


# ─── Search functions ─────────────────────────────────────────────────────────


def _search_catalog(
    catalog: list[dict],
    query_tokens: list[str],
    max_results: int = 20,
) -> list[dict[str, Any]]:
    """Score bundled catalog entries against query tokens."""
    candidates = []
    for entry in catalog:
        s = _score(entry["path"], entry["description"], query_tokens)
        if s == 0 and query_tokens:
            continue
        name = entry["path"].split("/")[-1]
        folder = "/".join(entry["path"].split("/")[:-1])
        candidates.append(
            {
                "source": entry["source"],
                "name": name,
                "description": entry["description"],
                "manufacturer": entry["manufacturer"],
                "package": folder.replace(".3dshapes", ""),
                "url": entry["url"],
                "file_format": _file_format(name),
                "match_score": round(s, 2),
                "confidence_hint": entry["confidence"],
                "catalog": "bundled",
            }
        )
    candidates.sort(key=lambda c: c["match_score"], reverse=True)
    return candidates[:max_results]


def _search_tree(
    tree: dict[str, str],
    query_tokens: list[str],
    source: str,
    manufacturer: str,
    confidence: str,
    path_prefix: str = "",
    max_results: int = 20,
) -> list[dict[str, Any]]:
    """Search a cached GitHub tree dict against query tokens."""
    candidates = []
    for path, cdn_url in tree.items():
        if path_prefix and not path.startswith(path_prefix):
            continue
        name = path.split("/")[-1]
        if not _is_model_file(name):
            continue
        s = _score(path, name, query_tokens)
        if s == 0 and query_tokens:
            continue
        folder = "/".join(path.split("/")[:-1])
        candidates.append(
            {
                "source": source,
                "name": name,
                "description": f"{source} — {folder}",
                "manufacturer": manufacturer,
                "package": folder.replace(".3dshapes", ""),
                "url": cdn_url,
                "file_format": _file_format(name),
                "match_score": round(s, 2),
                "confidence_hint": confidence,
                "catalog": "dynamic",
            }
        )
    candidates.sort(key=lambda c: c["match_score"], reverse=True)
    return candidates[:max_results]


# ─── EasyEDA / SnapEDA ────────────────────────────────────────────────────────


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
                "package": item.get("package", ""),
                "url": url,
                "file_format": "step",
                "match_score": 0.4,
                "confidence_hint": "Medium — community-contributed, verify before use",
            }
        )
    return candidates


# ─── Validation ───────────────────────────────────────────────────────────────


def _validate_model(content: bytes, filename: str) -> tuple[bool, str]:
    ext = os.path.splitext(filename.lower())[1]
    head = content[:1024].decode("utf-8", errors="ignore")

    if "<html" in head.lower() or "<!doctype html" in head.lower():
        return False, "Response is HTML — login wall, 404, or redirect"

    if ext in (".step", ".stp"):
        if len(content) < _MIN_STEP_BYTES:
            return False, f"File too small ({len(content):,} bytes)"
        if "ISO-10303-21" not in head.upper():
            return False, "Missing ISO-10303-21 header — not a valid STEP file"
        return True, f"Valid STEP ({len(content):,} bytes)"

    if ext == ".x3d":
        if len(content) < _MIN_X3D_BYTES:
            return False, f"File too small ({len(content):,} bytes)"
        if "<x3d" not in head.lower() and "<?xml" not in head.lower():
            return False, "Not a valid X3D file (missing XML/X3D header)"
        return True, f"Valid X3D ({len(content):,} bytes)"

    if ext == ".wrl":
        if len(content) < _MIN_WRL_BYTES:
            return False, f"File too small ({len(content):,} bytes)"
        if "#vrml" not in head.lower():
            return False, "Not a valid WRL/VRML file (missing #VRML header)"
        return True, f"Valid WRL/VRML ({len(content):,} bytes)"

    if len(content) < _MIN_STEP_BYTES:
        return False, f"File too small ({len(content):,} bytes)"
    if "ISO-10303-21" in head.upper():
        return True, f"Valid STEP ({len(content):,} bytes)"
    return False, f"Unknown format, no recognized header for extension '{ext}'"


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

        # Remove ALL existing (model ...) blocks using depth counting — regex can't
        # handle nested parens like (offset (xyz 0 0 0)) and corrupts the file.
        def _strip_model_blocks(text: str) -> str:
            result = []
            i = 0
            while i < len(text):
                # Look for (model "
                m = re.search(r'\(model\s+"', text[i:])
                if not m:
                    result.append(text[i:])
                    break
                start = i + m.start()
                # Consume whitespace before the model block
                ws_start = start
                while ws_start > i and text[ws_start - 1] in " \t\n\r":
                    ws_start -= 1
                result.append(text[i:ws_start])
                # Walk to end of model block using depth counting
                depth = 0
                j = start
                while j < len(text):
                    if text[j] == "(":
                        depth += 1
                    elif text[j] == ")":
                        depth -= 1
                        if depth == 0:
                            i = j + 1
                            break
                    j += 1
                else:
                    i = len(text)
            return "".join(result)

        fp_clean = _strip_model_blocks(fp_block)
        # fp_clean ends with the footprint's closing ')' — insert model before it
        new_fp = fp_clean.rstrip()
        if new_fp.endswith(")"):
            new_fp = new_fp[:-1].rstrip() + model_block + "\n)"
        else:
            new_fp = fp_clean + model_block + "\n)"
        new_content = content[:fp_start] + new_fp + content[fp_end + 1 :]

        with open(pcb_path, "w") as f:
            f.write(new_content)

        return True, f"Linked {kicad_path} → {reference}"

    except Exception as e:
        return False, f"PCB link error: {e}"


# ─── MCP tools ────────────────────────────────────────────────────────────────


def search_3d_models(
    component_name: str,
    keywords: str = "",
) -> dict[str, Any]:
    """Search for 3D model files (STEP/X3D/WRL) for KiCad components.

    Sources (in priority order):
      1. Bundled catalog — verified paths, works fully offline via jsDelivr CDN
         Covers: LEDs, resistors, capacitors, diodes, DIP/SOIC/QFP/SOT packages,
         TO-92/TO-220, pin headers, JST connectors, crystals, batteries,
         ESP32-WROOM-32, ESP-12E, Arduino Nano/Micro/Pro Mini/Nano Every (X3D)
      2. GitHub API tree (disk-cached 24h) — full repo discovery when available
      3. jsDelivr listing — for repos with public listings (no rate limit)
      4. EasyEDA/LCSC — manufacturer-verified models
      5. SnapEDA — community-contributed models

    Returns a ranked list of candidates. YOU (the AI) must evaluate every
    candidate before calling download_3d_model:
      - Check name/description match what was placed in the schematic
      - Higher match_score = better match
      - All formats (step/x3d/wrl) are KiCad-compatible — do not skip X3D/WRL
      - Only call download_3d_model once confident

    Args:
        component_name: What to search for, e.g. "Arduino Nano", "ESP32", "LED 5mm".
        keywords: Extra terms, e.g. "through-hole", "SMD", "DIP-28".
    """
    query = f"{component_name} {keywords}".strip()
    logger.info("Searching 3D models: %s", query)
    query_tokens = _tokenize(query)

    all_candidates: list[dict[str, Any]] = []
    source_counts: dict[str, int] = {}
    rate_limited = False

    # ── Tier 1: Bundled catalog (always works offline) ──────────────────
    kicad_bundled = _search_catalog(get_kicad_catalog(), query_tokens)
    g200kg_bundled = _search_catalog(get_g200kg_catalog(), query_tokens)
    sparkfun_bundled = _search_catalog(get_sparkfun_catalog(), query_tokens)
    source_counts["kicad_bundled"] = len(kicad_bundled)
    source_counts["g200kg_bundled"] = len(g200kg_bundled)
    source_counts["sparkfun_bundled"] = len(sparkfun_bundled)
    all_candidates.extend(kicad_bundled)
    all_candidates.extend(g200kg_bundled)
    all_candidates.extend(sparkfun_bundled)

    # ── Tier 2: GitHub API full tree (1 call/day, disk-cached) ──────────
    repos = [
        ("KiCad/kicad-packages3D", "master",
         "KiCad Official Library", "KiCad",
         "High — official KiCad model, verified via GitHub tree", ""),
        ("sparkfun/SparkFun-KiCad-Libraries", "main",
         "SparkFun KiCad Libraries", "SparkFun",
         "High — SparkFun-maintained library", "3dmodels/"),
    ]
    for owner_repo, branch, source, mfr, conf, prefix in repos:
        tree, err = _get_repo_tree(owner_repo, branch)
        if err == "github_rate_limited":
            rate_limited = True
        results = _search_tree(tree, query_tokens, source, mfr, conf, prefix)
        # Deduplicate vs bundled (same path = skip)
        bundled_names = {c["name"] for c in all_candidates if c.get("source") == source}
        fresh = [r for r in results if r["name"] not in bundled_names]
        source_counts[f"{source} (dynamic)"] = len(fresh)
        all_candidates.extend(fresh)

    # ── Tier 3: jsDelivr listing for g200kg (no rate limit) ─────────────
    g200kg_tree = _get_jsdelivr_tree("g200kg/kicad-lib-arduino", "master")
    g200kg_dynamic = _search_tree(
        g200kg_tree, query_tokens,
        "g200kg Arduino KiCad Library", "Arduino",
        "High — dedicated Arduino library, X3D format supported by KiCad",
        "Arduino.3dshapes/",
    )
    bundled_names = {c["name"] for c in all_candidates if "g200kg" in c.get("source", "")}
    fresh_g200kg = [r for r in g200kg_dynamic if r["name"] not in bundled_names]
    source_counts["g200kg (dynamic)"] = len(fresh_g200kg)
    all_candidates.extend(fresh_g200kg)

    # ── Tier 4: EasyEDA / SnapEDA ────────────────────────────────────────
    easyeda = _search_easyeda(query)
    snapeda = _search_snapeda(query)
    source_counts["easyeda_lcsc"] = len(easyeda)
    source_counts["snapeda"] = len(snapeda)
    all_candidates.extend(easyeda)
    all_candidates.extend(snapeda)

    result: dict[str, Any] = {
        "success": True,
        "query": query,
        "total": len(all_candidates),
        "total_candidates": len(all_candidates),
        "sources": source_counts,
        "supported_formats": ["step", "x3d", "wrl"],
        "candidates": all_candidates,
        "ai_instruction": (
            "Read every candidate. Pick the one whose name/description best matches "
            "what was placed. Higher match_score = better fit. "
            "KiCad Official bundled candidates are pre-verified paths. "
            "All formats (step/x3d/wrl) are supported by KiCad. "
            "Only call download_3d_model once you are confident."
        ),
    }

    if rate_limited and len(all_candidates) <= (
        len(kicad_bundled) + len(g200kg_bundled) + len(sparkfun_bundled)
    ):
        result["note"] = (
            "GitHub API rate limited for dynamic discovery. "
            "Bundled catalog results above still work — those paths are pre-verified. "
            "Add a GitHub token in Settings for full discovery (5000 req/hr)."
        )

    return result


def download_3d_model(
    url: str,
    project_path: str,
    reference: str,
    filename: str = "",
) -> dict[str, Any]:
    """Download a 3D model (STEP, X3D, or WRL), validate it, save it, and link it in the PCB.

    Validates STEP (ISO-10303-21), X3D (XML header), and WRL (VRML header).
    Refuses HTML pages and files without valid headers.
    If validation fails, pick a different candidate.

    Args:
        url: Direct download URL from search_3d_models candidates.
        project_path: Absolute path to the KiCad project directory.
        reference: Component reference in the PCB (e.g. "U1", "SW1", "BT1").
        filename: Filename to save as (default: from URL). Must include extension.
    """
    project_path = os.path.expanduser(project_path)
    models_dir = os.path.join(project_path, "3d_models")
    os.makedirs(models_dir, exist_ok=True)

    if not filename:
        filename = urllib.parse.unquote(url.split("/")[-1].split("?")[0])
        if not filename.lower().endswith(_MODEL_EXTENSIONS):
            filename += ".step"

    save_path = os.path.join(models_dir, filename)

    # Skip download if the file already exists and is non-empty
    if os.path.isfile(save_path) and os.path.getsize(save_path) > 0:
        logger.info("Using cached model: %s", save_path)
        size_bytes = os.path.getsize(save_path)
        reason = f"Cached ({size_bytes:,} bytes)"
    else:
        logger.info("Downloading: %s", url)
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "KiCad-Agentic-Studio/1.0", "Accept": "*/*"},
        )
        try:
            with urllib.request.urlopen(req, timeout=_TIMEOUT) as r:  # nosec B310
                content = r.read(_MAX_DOWNLOAD_BYTES)
        except Exception as e:
            return {"success": False, "error": f"Download failed: {e}. Try a different URL."}

        valid, reason = _validate_model(content, filename)
        if not valid:
            return {
                "success": False,
                "error": f"Validation failed: {reason}",
                "url": url,
                "bytes_received": len(content),
                "preview": content[:300].decode("utf-8", errors="replace"),
                "action": "Pick a different candidate from search_3d_models.",
            }

        with open(save_path, "wb") as f:
            f.write(content)
        size_bytes = len(content)

    project_name = os.path.basename(project_path.rstrip("/"))
    pcb_path = os.path.join(project_path, f"{project_name}.kicad_pcb")
    pcb_linked, link_msg = False, "PCB file not found — model saved but not linked yet"

    if os.path.exists(pcb_path):
        pcb_linked, link_msg = _link_model_in_pcb(pcb_path, reference, save_path)

    return {
        "success": True,
        "saved_to": save_path,
        "file_format": _file_format(filename),
        "size_bytes": size_bytes,
        "validation": reason,
        "pcb_linked": pcb_linked,
        "pcb_message": link_msg,
    }


def register_model_tools(mcp: FastMCP) -> None:
    mcp.tool()(search_3d_models)
    mcp.tool()(download_3d_model)
