# Architecture

KiCad Agentic Studio is a layered system. Each layer communicates with the next — the user only ever sees the top layer (the chat + viewer UI).

---

## Layer Overview

```
┌─────────────────────────────────────────────────────────┐
│  Layer 4: Electron Shell                                │
│  Wraps the whole app, auto-starts backend processes     │
│  Packages as .dmg / .exe / .deb for distribution       │
└──────────────────────────┬──────────────────────────────┘
                           │ IPC / localhost
┌──────────────────────────▼──────────────────────────────┐
│  Layer 3: React Studio UI  (studio-ui/)                 │
│  ├── Chat panel (WebSocket streaming)                   │
│  ├── Schematic viewer (.kicad_sch renderer)             │
│  ├── PCB layout viewer (.kicad_pcb renderer)            │
│  ├── 3D board preview                                   │
│  └── Simulation waveforms (ngspice output)              │
└──────────────────────────┬──────────────────────────────┘
                           │ HTTP / WebSocket (localhost)
┌──────────────────────────▼──────────────────────────────┐
│  Layer 2: NestJS Agent Backend  (agent-backend/)        │
│  ├── AI orchestration (Claude / ChatGPT / OpenRouter)   │
│  ├── LangGraph multi-step design workflows              │
│  ├── Component sourcing (JLCPCB + DigiKey/Mouser APIs)  │
│  └── Git project management (auto-commits)              │
└──────────────────────────┬──────────────────────────────┘
                           │ stdio / subprocess
┌──────────────────────────▼──────────────────────────────┐
│  Layer 1: MCP Server  (mcp-server/)                     │
│  ├── Read/write .kicad_sch and .kicad_pcb files         │
│  ├── kicad-cli: DRC, Gerber export, BOM export          │
│  ├── ngspice: headless circuit simulation               │
│  └── KiCad symbol/footprint library access              │
└──────────────────────────┬──────────────────────────────┘
                           │ kicad-cli / file I/O
┌──────────────────────────▼──────────────────────────────┐
│  Layer 0: KiCad (user-installed)                        │
│  Runs headless — GUI never opens                        │
│  Provides: kicad-cli, Python scripting API, file formats│
└─────────────────────────────────────────────────────────┘
```

---

## Communication Details

### Electron ↔ NestJS Backend
- NestJS starts on `localhost:3001` when Electron launches
- React UI (served on `localhost:5173` in dev, bundled in prod) calls REST + WebSocket
- Electron main process spawns NestJS and MCP server as child processes

### NestJS ↔ MCP Server
- MCP server started via `uv run python main.py` subprocess
- Communication via stdio using the MCP protocol (JSON-RPC)
- NestJS acts as MCP client, calling tools exposed by the server

### MCP Server ↔ KiCad
- Reads/writes `.kicad_sch` and `.kicad_pcb` files directly (structured text format)
- Runs `kicad-cli` for: DRC, Gerber export, BOM export, ERC
- Accesses KiCad's Python scripting API (`pcbnew`) where available
- KiCad GUI never opens — all operations are headless

### NestJS ↔ AI APIs
- Claude: Anthropic SDK, streaming tool calls
- ChatGPT: OpenAI SDK, streaming
- OpenRouter: OpenAI-compatible API, streaming
- User's API key stored locally in encrypted Electron store

### NestJS ↔ Component APIs
- JLCPCB/LCSC: part search, stock check, pricing
- DigiKey: DigiKey API v4
- Mouser: Mouser API
- Results cached locally to reduce API calls

---

## Data Flow: Designing a Circuit

```
1. User types: "Design a buck converter 12V → 5V 2A"

2. NestJS receives message → starts LangGraph workflow:
   a. Claude reasons about topology (synchronous buck)
   b. Claude calculates component values (inductor, caps, MOSFET)
   c. Claude searches JLCPCB for real available parts
   d. NestJS calls MCP tool: generate_schematic(components, connections)
   e. MCP server writes .kicad_sch file to project folder
   f. NestJS calls MCP tool: run_drc()
   g. DRC results fed back to Claude → fixes if needed
   h. NestJS calls MCP tool: run_simulation(netlist)
   i. ngspice runs, returns waveform data
   j. NestJS calls MCP tool: export_gerbers()

3. Each step streams progress tokens back to React UI via WebSocket

4. React UI:
   - Updates chat with streaming text
   - Reloads schematic viewer when .kicad_sch changes
   - Shows simulation waveforms when ngspice returns
   - Shows BOM table with live pricing

5. Git auto-commits the .kicad_sch and .kicad_pcb after each successful step
```

---

## Project File Structure

```
kicad-agentic-studio/
├── electron/                   ← Electron main + preload scripts
│   ├── main.ts                 ← App entry, spawns backends
│   ├── preload.ts              ← IPC bridge to renderer
│   └── package.json
│
├── studio-ui/                  ← React + Vite frontend
│   ├── src/
│   │   ├── components/
│   │   │   ├── Chat/           ← Chat panel + message streaming
│   │   │   ├── SchematicView/  ← .kicad_sch renderer
│   │   │   ├── PCBView/        ← .kicad_pcb renderer
│   │   │   ├── ThreeView/      ← 3D preview
│   │   │   └── SimView/        ← ngspice waveform charts
│   │   └── package.json
│
├── agent-backend/              ← NestJS API
│   ├── src/
│   │   ├── chat/               ← WebSocket gateway + streaming
│   │   ├── ai/                 ← Claude / ChatGPT / OpenRouter adapters
│   │   ├── workflows/          ← LangGraph design workflows
│   │   ├── mcp/                ← MCP client (talks to mcp-server)
│   │   ├── sourcing/           ← JLCPCB + DigiKey APIs
│   │   └── projects/           ← Git project management
│   └── package.json
│
├── mcp-server/                 ← KiCad MCP server (Python)
│   ├── kicad_mcp/              ← Core server code
│   ├── main.py                 ← Server entry point
│   └── pyproject.toml
│
├── package.json                ← Root workspace
└── .github/workflows/
    ├── ci.yml                  ← Tests + lint on every PR
    └── release.yml             ← Build + publish on version tag
```

---

## Key Design Decisions

**Why Electron?** — Needs to run Python subprocess (MCP server) and access local filesystem (KiCad files). Web apps can't do this without a local backend. Electron bundles everything into one installable app.

**Why NestJS?** — Strong typing, dependency injection, and WebSocket support out of the box. Familiar for the team. Scales well as the backend grows.

**Why MCP protocol?** — Standard protocol means the MCP server can also work standalone with Claude Desktop, Cursor, or any other MCP client. Keeps the Python layer reusable.

**Why Git for projects?** — PCB design files are text-based. Git gives free versioning, branching, and collaboration without building a custom version control system.

**Why headless KiCad?** — The GUI is for human interaction. The agent interacts via file I/O and kicad-cli. This is faster, scriptable, and doesn't require a display.
