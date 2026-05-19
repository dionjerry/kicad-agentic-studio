"""MCP client — spawns the mcp-server subprocess and calls its tools."""

import asyncio
import json
import os
from pathlib import Path
from typing import Any


class MCPClient:
    """Manages the mcp-server subprocess and communicates via stdio JSON-RPC."""

    def __init__(self, server_script: str):
        self.server_script = server_script
        self._process: asyncio.subprocess.Process | None = None
        self._request_id = 0
        self._lock = asyncio.Lock()
        self._cached_tools: list[dict[str, Any]] | None = None

    async def start(self) -> None:
        self._cached_tools = None  # invalidate on restart
        mcp_dir = str(Path(self.server_script).parent)
        venv_python = Path(mcp_dir) / ".venv" / "bin" / "python"
        if venv_python.exists():
            cmd = [str(venv_python), self.server_script]
        else:
            cmd = ["uv", "run", "--directory", mcp_dir, "python", self.server_script]

        # Inject tokens from app settings into the subprocess environment.
        # model_tools.py reads GITHUB_TOKEN for authenticated GitHub API requests.
        env = dict(os.environ)
        try:
            from src.settings.config import load_config
            config = load_config()
            if config.github_token:
                env["GITHUB_TOKEN"] = config.github_token
        except Exception:
            pass  # settings unavailable — subprocess inherits ambient env as-is

        self._process = await asyncio.create_subprocess_exec(
            *cmd,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=mcp_dir,
            env=env,
            limit=8 * 1024 * 1024,  # 8 MB — large schematics exceed the 64 KB default
        )
        await self._initialize()

    async def stop(self) -> None:
        if self._process:
            self._process.terminate()
            await self._process.wait()
            self._process = None

    def _is_alive(self) -> bool:
        return self._process is not None and self._process.returncode is None

    async def _send(self, method: str, params: dict[str, Any] | None = None) -> Any:
        if not self._is_alive():
            raise RuntimeError("MCP server is not running — please restart the backend")

        async with self._lock:
            self._request_id += 1
            request = {
                "jsonrpc": "2.0",
                "id": self._request_id,
                "method": method,
                "params": params or {},
            }
            payload = (json.dumps(request) + "\n").encode()
            self._process.stdin.write(payload)
            await self._process.stdin.drain()

            timeout = 90.0 if method == "tools/call" else 30.0
            deadline = asyncio.get_event_loop().time() + timeout
            while True:
                remaining = deadline - asyncio.get_event_loop().time()
                if remaining <= 0:
                    raise RuntimeError(
                        f"MCP tool timed out after {timeout:.0f}s (method={method}). "
                        "The MCP server may be stuck — restart the backend."
                    )
                try:
                    line = await asyncio.wait_for(
                        self._process.stdout.readline(), timeout=remaining
                    )
                except asyncio.TimeoutError as err:
                    raise RuntimeError(
                        f"MCP tool timed out after {timeout:.0f}s (method={method}). "
                        "The MCP server may be stuck — restart the backend."
                    ) from err
                if not line:
                    raise RuntimeError("MCP server closed its stdout unexpectedly")
                try:
                    response = json.loads(line.decode().strip())
                    if response.get("id") == self._request_id:
                        if "error" in response:
                            raise RuntimeError(response["error"].get("message", "MCP error"))
                        return response.get("result")
                except json.JSONDecodeError:
                    continue

    async def _notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        """Send a JSON-RPC notification (no id, no response expected)."""
        notification: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params:
            notification["params"] = params
        payload = (json.dumps(notification) + "\n").encode()
        self._process.stdin.write(payload)
        await self._process.stdin.drain()

    async def _initialize(self) -> None:
        await self._send(
            "initialize",
            {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "kicad-agentic-studio", "version": "0.1.0"},
            },
        )
        await self._notify("notifications/initialized")

    async def list_tools(self) -> list[dict[str, Any]]:
        if self._cached_tools is not None:
            return self._cached_tools
        if not self._is_alive():
            await self.start()
        try:
            result = await self._send("tools/list")
            tools = result.get("tools", []) if result else []
        except RuntimeError:
            import logging

            logging.getLogger(__name__).warning("list_tools failed, restarting MCP and retrying")
            await self.start()
            result = await self._send("tools/list")
            tools = result.get("tools", []) if result else []
        self._cached_tools = tools
        return tools

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        if not self._is_alive():
            # Auto-restart dead MCP process
            import logging

            logging.getLogger(__name__).warning("MCP process dead — restarting")
            await self.start()
        result = await self._send("tools/call", {"name": name, "arguments": arguments})
        if result and "content" in result:
            contents = result["content"]
            if contents and contents[0].get("type") == "text":
                return contents[0]["text"]
        return result

    def get_tool_definitions(self, tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Convert MCP tool list to Claude-compatible tool definitions."""
        return [
            {
                "name": t["name"],
                "description": t.get("description", ""),
                "input_schema": t.get("inputSchema", {"type": "object", "properties": {}}),
            }
            for t in tools
        ]


# Singleton instance managed by the FastAPI app lifecycle
_client: MCPClient | None = None


def get_mcp_client() -> MCPClient:
    if _client is None:
        raise RuntimeError("MCP client not initialised")
    return _client


async def init_mcp_client(server_script: str) -> MCPClient:
    global _client
    _client = MCPClient(server_script)
    await _client.start()
    return _client


async def shutdown_mcp_client() -> None:
    global _client
    if _client:
        await _client.stop()
        _client = None
