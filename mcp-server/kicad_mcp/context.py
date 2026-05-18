"""
Lifespan context management for KiCad MCP Server.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
import logging
import os
import shutil
from typing import Any

from mcp.server.fastmcp import FastMCP


def _check_kicad_cli() -> str | None:
    """Return path to kicad-cli or None if not found."""
    # Check PATH first
    found = shutil.which("kicad-cli")
    if found:
        return found
    # macOS default install location
    macos_path = "/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli"
    if os.path.exists(macos_path):
        return macos_path
    return None


def _check_ngspice() -> str | None:
    """Return path to ngspice or None if not found."""
    found = shutil.which("ngspice")
    if found:
        return found
    for path in ["/opt/homebrew/bin/ngspice", "/usr/local/bin/ngspice", "/usr/bin/ngspice"]:
        if os.path.exists(path):
            return path
    return None


@dataclass
class KiCadAppContext:
    """Type-safe context for KiCad MCP server."""

    kicad_modules_available: bool
    kicad_cli_path: str | None
    ngspice_path: str | None
    cache: dict[str, Any] = field(default_factory=dict)


@asynccontextmanager
async def kicad_lifespan(
    server: FastMCP, kicad_modules_available: bool = False
) -> AsyncIterator[KiCadAppContext]:
    """Manage KiCad MCP server lifecycle with type-safe context."""
    logging.info("Starting KiCad MCP server initialization")

    kicad_cli = _check_kicad_cli()
    ngspice = _check_ngspice()

    if kicad_cli:
        logging.info(f"kicad-cli found: {kicad_cli}")
    else:
        logging.warning(
            "kicad-cli NOT found. Install KiCad 9+ from https://www.kicad.org/download/. "
            "PCB export, DRC, and 3D render will be unavailable."
        )

    if ngspice:
        logging.info(f"ngspice found: {ngspice}")
    else:
        logging.warning(
            "ngspice NOT found. Install with: brew install ngspice (macOS) "
            "or apt install ngspice (Linux). Simulation will be unavailable."
        )

    cache: dict[str, Any] = {}

    try:
        logging.info("KiCad MCP server initialization complete")
        yield KiCadAppContext(
            kicad_modules_available=kicad_modules_available,
            kicad_cli_path=kicad_cli,
            ngspice_path=ngspice,
            cache=cache,
        )
    finally:
        logging.info("Shutting down KiCad MCP server")
        if cache:
            logging.info(f"Clearing cache with {len(cache)} entries")
            cache.clear()
        logging.info("KiCad MCP server shutdown complete")
