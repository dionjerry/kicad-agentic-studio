# KiCad Agentic Studio

**The Cursor for electronics design.** Chat with an AI to design, simulate, and manufacture real PCBs — powered by KiCad.

---

## What Is This?

KiCad Agentic Studio is a desktop application that wraps KiCad with an AI agent. Instead of learning KiCad's interface, you describe what you want to build in plain text, and the agent designs it for you — generating real `.kicad_sch` and `.kicad_pcb` files you can send straight to a manufacturer.

```
You: "Design a LoRa sensor node that runs on 2 AA batteries for 6 months"
     ↓
Agent selects components, calculates power budget, generates schematic
     ↓
Live PCB viewer shows the board being laid out in real-time
     ↓
Simulation validates the circuit before you spend money on PCBs
     ↓
One click → Gerber files + JLCPCB/DigiKey BOM ready to order
```

## Key Differentiators

| Feature | KiCad Agentic Studio | Just using ChatGPT |
|---------|----------------------|-------------------|
| Generates real KiCad files | ✅ | ❌ Text only |
| Live visual feedback | ✅ Schematic + PCB + 3D | ❌ |
| Validates via simulation | ✅ ngspice | ❌ |
| One-click manufacturing | ✅ JLCPCB + DigiKey | ❌ |
| Works with your KiCad install | ✅ | ❌ |

---

## Architecture

```
KiCad Agentic Studio (Electron App)
├── React UI
│   ├── Chat panel         — streaming AI conversation
│   ├── Schematic viewer   — live .kicad_sch rendering
│   ├── PCB layout viewer  — live .kicad_pcb rendering
│   ├── 3D board preview   — real-time 3D render
│   └── Simulation graphs  — ngspice waveforms
│
├── NestJS Agent Backend (bundled, localhost)
│   ├── AI orchestration   — Claude / ChatGPT / OpenRouter
│   ├── LangGraph workflows — multi-step design planning
│   ├── Component sourcing — JLCPCB + DigiKey/Mouser APIs
│   └── Git project mgmt   — auto-commits every design change
│
└── MCP Server / Python (bundled, auto-started)
    ├── File I/O           — read/write .kicad_sch + .kicad_pcb
    ├── kicad-cli          — DRC, Gerber export, BOM export
    ├── ngspice            — headless circuit simulation
    └── Symbol libraries   — KiCad component database
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for full details.

---

## Prerequisites

- **KiCad 9.0+** — [download here](https://www.kicad.org/download/)
- **Node.js 20+**
- **Python 3.10+**
- **uv** — `pip install uv`
- An AI API key: [Claude](https://console.anthropic.com), [OpenAI](https://platform.openai.com), or [OpenRouter](https://openrouter.ai) (free models available)

---

## Quick Start (Development)

```bash
# Clone the repo
git clone https://github.com/dionjerry/kicad-agentic-studio.git
cd kicad-agentic-studio

# Install Node dependencies
npm install

# Install Python dependencies for the MCP server
cd mcp-server && uv sync && cd ..

# Copy environment config
cp mcp-server/.env.example mcp-server/.env
# Edit mcp-server/.env with your KiCad install path

# Run everything
npm run dev
```

The studio opens at `http://localhost:5173` in development mode.  
On first launch, the setup wizard guides you through connecting KiCad and your AI API key.

---

## Project Structure

```
kicad-agentic-studio/
├── electron/          ← Electron shell (Phase 5)
├── studio-ui/         ← React + PCB viewers (Phase 4)
├── agent-backend/     ← NestJS AI orchestration (Phase 1)
├── mcp-server/        ← KiCad MCP server (current base)
└── .github/workflows/ ← CI + multi-platform release builds
```

---

## Roadmap

See [ROADMAP.md](ROADMAP.md) for the full phased plan.

| Phase | What | Status |
|-------|------|--------|
| 0 | Monorepo scaffold, docs, dev environment | ✅ Done |
| 1 | NestJS agent backend + AI orchestration | 🔜 Next |
| 2 | Schematic generation (text → .kicad_sch) | Planned |
| 3 | Simulation + component sourcing | Planned |
| 4 | React studio UI + live PCB viewer | Planned |
| 5 | Electron packaging (Mac/Win/Linux) | Planned |
| 6 | Setup wizard + onboarding | Planned |

---

## AI Models Supported

The studio brings your own API key — no subscription to us.

- **Claude** (Anthropic) — best circuit reasoning
- **ChatGPT** (OpenAI) — GPT-4o and above
- **OpenRouter** — access to free and open-source models

---

## Contributing

This is an open-source project. Contributions welcome.

```bash
git checkout -b feature/your-feature
# make changes
git push origin feature/your-feature
# open a PR against develop
```

**Branch strategy:**
- `main` → stable releases
- `develop` → active development
- `feature/*` → feature branches

---

## License

MIT — see [LICENSE](LICENSE)

---

> Built on top of [lamaalrajih/kicad-mcp](https://github.com/lamaalrajih/kicad-mcp) (upstream MCP server)
