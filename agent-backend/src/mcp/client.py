"""MCP client — spawns the mcp-server subprocess and calls its tools."""

import asyncio
import json
from pathlib import Path
from typing import Any


class MCPClient:
    """Manages the mcp-server subprocess and communicates via stdio JSON-RPC."""

    def __init__(self, server_script: str):
        self.server_script = server_script
        self._process: asyncio.subprocess.Process | None = None
        self._request_id = 0
        self._lock = asyncio.Lock()

    async def start(self) -> None:
        mcp_dir = str(Path(self.server_script).parent)
        venv_python = Path(mcp_dir) / ".venv" / "bin" / "python"
        if venv_python.exists():
            cmd = [str(venv_python), self.server_script]
        else:
            # Fallback: use uv run from the mcp-server directory
            cmd = ["uv", "run", "--directory", mcp_dir, "python", self.server_script]

        self._process = await asyncio.create_subprocess_exec(
            *cmd,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=mcp_dir,
        )
        await self._initialize()

    async def stop(self) -> None:
        if self._process:
            self._process.terminate()
            await self._process.wait()
            self._process = None

    async def _send(self, method: str, params: dict[str, Any] | None = None) -> Any:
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

            while True:
                line = await self._process.stdout.readline()
                if not line:
                    break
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
        result = await self._send("tools/list")
        return result.get("tools", []) if result else []

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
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
