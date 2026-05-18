# KiCad MCP Server

This is the MCP (Model Context Protocol) server component of [KiCad Agentic Studio](../README.md).

It provides KiCad automation tools — project analysis, BOM generation, DRC, netlist parsing, and file exports — that the AI agent backend calls via the MCP protocol.

## Documentation

- [Full project README](../README.md)
- [Architecture](../ARCHITECTURE.md)
- [Roadmap](../ROADMAP.md)
- [Configuration](docs/configuration.md)
- [Development guide](docs/development.md)
- [Troubleshooting](docs/troubleshooting.md)

## Running standalone

```bash
cd mcp-server
uv sync
uv run python main.py
```

## Original upstream

This component is based on [lamaalrajih/kicad-mcp](https://github.com/lamaalrajih/kicad-mcp).
