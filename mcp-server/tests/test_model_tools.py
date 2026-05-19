"""Tests for 3D model search, validation, download caching, and Arduino board MCP."""

import json
import os
import time
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from kicad_mcp.tools.model_catalog import (
    get_g200kg_catalog,
    get_kicad_catalog,
    get_sparkfun_catalog,
)
from kicad_mcp.tools.model_tools import (
    _file_format,
    _is_model_file,
    _validate_model,
    _cache_file,
    _load_cache,
    _save_cache,
    _mem_cache,
    download_3d_model,
    search_3d_models,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_http_response(content: bytes):
    mock = MagicMock()
    mock.read.return_value = content
    mock.status = 200
    mock.__enter__ = lambda s: s
    mock.__exit__ = MagicMock(return_value=False)
    return mock


FAKE_STEP = b"ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('Arduino Nano'),'2;1');\n" + b"X" * 6000
FAKE_X3D = b'<?xml version="1.0"?>\n<!DOCTYPE X3D PUBLIC "ISO//Web3D//DTD X3D 3.0//EN" "">\n<X3D>\n</X3D>\n' + b"X" * 600
FAKE_HTML = b"<!DOCTYPE html><html><body>404 Not Found</body></html>"
FAKE_WRL = b"#VRML V2.0 utf8\n" + b"X" * 600


# ---------------------------------------------------------------------------
# _is_model_file
# ---------------------------------------------------------------------------

def test_is_model_file_step():
    assert _is_model_file("part.step") is True
    assert _is_model_file("PART.STEP") is True
    assert _is_model_file("part.stp") is True


def test_is_model_file_x3d():
    assert _is_model_file("arduino_nano.x3d") is True


def test_is_model_file_wrl():
    assert _is_model_file("led.wrl") is True


def test_is_model_file_rejects_non_model():
    assert _is_model_file("readme.md") is False
    assert _is_model_file("board.kicad_pcb") is False
    assert _is_model_file("page.html") is False


# ---------------------------------------------------------------------------
# _file_format
# ---------------------------------------------------------------------------

def test_file_format_step():
    assert _file_format("part.step") == "step"
    assert _file_format("part.stp") == "step"


def test_file_format_x3d():
    assert _file_format("arduino_nano.x3d") == "x3d"


def test_file_format_wrl():
    assert _file_format("led.wrl") == "wrl"


# ---------------------------------------------------------------------------
# _validate_model — STEP
# ---------------------------------------------------------------------------

def test_validate_step_valid():
    ok, msg = _validate_model(FAKE_STEP, "part.step")
    assert ok is True
    assert "STEP" in msg


def test_validate_step_too_small():
    ok, msg = _validate_model(b"ISO-10303-21;\n", "part.step")
    assert ok is False
    assert "too small" in msg.lower()


def test_validate_step_bad_header():
    ok, msg = _validate_model(b"X" * 6000, "part.step")
    assert ok is False
    assert "ISO-10303-21" in msg


# ---------------------------------------------------------------------------
# _validate_model — X3D
# ---------------------------------------------------------------------------

def test_validate_x3d_xml_header():
    ok, msg = _validate_model(FAKE_X3D, "arduino_nano.x3d")
    assert ok is True
    assert "X3D" in msg


def test_validate_x3d_doctype_x3d_not_rejected_as_html():
    """X3D files with <!DOCTYPE X3D ...> must NOT be rejected as HTML."""
    content = b'<!DOCTYPE X3D PUBLIC "ISO//Web3D//DTD X3D 3.0//EN" "">\n<X3D>\n</X3D>\n' + b"X" * 600
    ok, msg = _validate_model(content, "arduino_nano.x3d")
    assert ok is True, f"X3D DOCTYPE falsely rejected: {msg}"


def test_validate_html_doctype_rejected():
    """Actual HTML pages must still be rejected."""
    ok, msg = _validate_model(FAKE_HTML, "part.step")
    assert ok is False
    assert "HTML" in msg or "html" in msg.lower()


def test_validate_x3d_too_small():
    ok, msg = _validate_model(b"<?xml", "part.x3d")
    assert ok is False
    assert "too small" in msg.lower()


def test_validate_x3d_bad_header():
    ok, msg = _validate_model(b"X" * 600, "part.x3d")
    assert ok is False


# ---------------------------------------------------------------------------
# _validate_model — WRL/VRML
# ---------------------------------------------------------------------------

def test_validate_wrl_valid():
    ok, msg = _validate_model(FAKE_WRL, "part.wrl")
    assert ok is True
    assert "WRL" in msg or "VRML" in msg


def test_validate_wrl_bad_header():
    ok, msg = _validate_model(b"X" * 600, "part.wrl")
    assert ok is False


# ---------------------------------------------------------------------------
# Disk cache
# ---------------------------------------------------------------------------

def test_cache_roundtrip(tmp_path):
    with patch("kicad_mcp.tools.model_tools._CACHE_DIR", tmp_path):
        _save_cache("test_key", {"hello": "world"})
        result = _load_cache("test_key")
    assert result == {"hello": "world"}


def test_cache_expired(tmp_path):
    with patch("kicad_mcp.tools.model_tools._CACHE_DIR", tmp_path):
        _save_cache("old_key", {"v": 1})
        # Backdating the file's mtime to simulate expiry
        cf = _cache_file("old_key")
        data = json.loads(cf.read_text())
        data["ts"] = time.time() - 90_000  # 25h ago
        cf.write_text(json.dumps(data))
        # Clear in-memory cache so it re-reads from disk
        _mem_cache.pop("old_key", None)
        result = _load_cache("old_key")
    assert result is None, "Expired cache entry should return None"


# ---------------------------------------------------------------------------
# Bundled catalog — Arduino models present
# ---------------------------------------------------------------------------

def test_g200kg_catalog_has_arduino_nano():
    catalog = get_g200kg_catalog()
    paths = [e["path"] for e in catalog]
    assert any("arduino_nano.x3d" in p for p in paths), "Arduino Nano X3D not in bundled catalog"


def test_g200kg_catalog_has_arduino_micro():
    catalog = get_g200kg_catalog()
    paths = [e["path"] for e in catalog]
    assert any("arduino_micro.x3d" in p for p in paths)


def test_g200kg_catalog_has_pro_mini():
    catalog = get_g200kg_catalog()
    paths = [e["path"] for e in catalog]
    assert any("arduino_pro_mini.x3d" in p for p in paths)


def test_g200kg_catalog_urls_use_jsdelivr():
    for entry in get_g200kg_catalog():
        assert "cdn.jsdelivr.net" in entry["url"], f"Non-CDN URL: {entry['url']}"


def test_kicad_catalog_non_empty():
    assert len(get_kicad_catalog()) > 10


def test_kicad_catalog_has_dip28():
    descs = [e["description"].lower() for e in get_kicad_catalog()]
    assert any("dip-28" in d or "atmega328" in d for d in descs)


def test_sparkfun_catalog_non_empty():
    assert len(get_sparkfun_catalog()) >= 1


# ---------------------------------------------------------------------------
# download_3d_model — skip re-download when file already on disk
# ---------------------------------------------------------------------------

def test_download_skips_if_file_exists(tmp_path):
    """File already on disk → no HTTP request should be made."""
    models_dir = tmp_path / "3d_models"
    models_dir.mkdir()
    existing = models_dir / "arduino_nano.x3d"
    existing.write_bytes(FAKE_X3D)

    with patch("urllib.request.urlopen") as mock_open:
        result = download_3d_model(
            url="https://cdn.jsdelivr.net/gh/g200kg/kicad-lib-arduino@master/Arduino.3dshapes/arduino_nano.x3d",
            project_path=str(tmp_path),
            reference="A1",
            filename="arduino_nano.x3d",
        )

    mock_open.assert_not_called()
    assert result["success"] is True
    assert "cached" in result["validation"].lower() or result["saved_to"].endswith("arduino_nano.x3d")


def test_download_fetches_when_file_missing(tmp_path):
    """File not on disk → should download and save."""
    with patch("urllib.request.urlopen", return_value=_make_http_response(FAKE_X3D)):
        result = download_3d_model(
            url="https://cdn.jsdelivr.net/gh/g200kg/kicad-lib-arduino@master/Arduino.3dshapes/arduino_nano.x3d",
            project_path=str(tmp_path),
            reference="A1",
            filename="arduino_nano.x3d",
        )

    assert result["success"] is True
    assert os.path.isfile(result["saved_to"])
    assert os.path.getsize(result["saved_to"]) > 0


def test_download_rejects_html_response(tmp_path):
    """HTML response (login wall / 404) must fail validation."""
    with patch("urllib.request.urlopen", return_value=_make_http_response(FAKE_HTML)):
        result = download_3d_model(
            url="https://cdn.jsdelivr.net/gh/g200kg/kicad-lib-arduino@master/Arduino.3dshapes/arduino_nano.x3d",
            project_path=str(tmp_path),
            reference="A1",
            filename="arduino_nano.x3d",
        )

    assert result["success"] is False
    assert "HTML" in result["error"] or "html" in result["error"].lower()


def test_download_step_model(tmp_path):
    """STEP model downloads and validates correctly."""
    with patch("urllib.request.urlopen", return_value=_make_http_response(FAKE_STEP)):
        result = download_3d_model(
            url="https://cdn.jsdelivr.net/gh/KiCad/kicad-packages3D@master/Package_DIP.3dshapes/DIP-28_W7.62mm.step",
            project_path=str(tmp_path),
            reference="U1",
            filename="DIP-28_W7.62mm.step",
        )

    assert result["success"] is True
    assert result["file_format"] == "step"
    assert result["size_bytes"] > 5000


# ---------------------------------------------------------------------------
# search_3d_models — bundled catalog returns Arduino results offline
# ---------------------------------------------------------------------------

def test_search_returns_arduino_nano_from_bundled_catalog():
    """Searching 'Arduino Nano' must hit the bundled catalog and return results
    even with no network (GitHub API and jsDelivr calls are stubbed out)."""
    with (
        patch("kicad_mcp.tools.model_tools._get_repo_tree", return_value=({}, None)),
        patch("kicad_mcp.tools.model_tools._get_jsdelivr_tree", return_value={}),
        patch("kicad_mcp.tools.model_tools._search_easyeda", return_value=[]),
        patch("kicad_mcp.tools.model_tools._search_snapeda", return_value=[]),
    ):
        result = search_3d_models(component_name="Arduino Nano")

    assert result["success"] is True
    assert result["total_candidates"] > 0
    names = [c["name"].lower() for c in result["candidates"]]
    assert any("arduino" in n for n in names), f"No Arduino model in: {names}"


def test_search_returns_results_for_resistor_offline():
    """Generic component search (resistor) works offline via bundled catalog."""
    with (
        patch("kicad_mcp.tools.model_tools._get_repo_tree", return_value=({}, None)),
        patch("kicad_mcp.tools.model_tools._get_jsdelivr_tree", return_value={}),
        patch("kicad_mcp.tools.model_tools._search_easyeda", return_value=[]),
        patch("kicad_mcp.tools.model_tools._search_snapeda", return_value=[]),
    ):
        result = search_3d_models(component_name="resistor 0805")

    assert result["success"] is True
    assert result["total_candidates"] > 0
