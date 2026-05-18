"""
KiCad MCP Server.

A Model Context Protocol (MCP) server for KiCad electronic design automation (EDA) files.
"""

from .config import *  # noqa: F401, F403
from .context import *  # noqa: F401, F403
from .server import *  # noqa: F401, F403

__version__ = "0.1.0"
__author__ = "Lama Al Rajih"
__description__ = "Model Context Protocol server for KiCad on Mac, Windows, and Linux"

__all__ = [
    # Package metadata
    "__version__",
    "__author__",
    "__description__",
    # Server creation / shutdown helpers
    "create_server",  # noqa: F405
    "add_cleanup_handler",  # noqa: F405
    "run_cleanup_handlers",  # noqa: F405
    "shutdown_server",  # noqa: F405
    # Lifespan / context helpers
    "kicad_lifespan",  # noqa: F405
    "KiCadAppContext",  # noqa: F405
]
