# Roadmap

KiCad Agentic Studio is built in phases. Each phase delivers working, usable functionality before the next phase begins.

---

## Phase 0 — Foundation ✅ (Current)

**Goal:** Monorepo scaffold, repo structure, documentation, dev environment wired up.

- [x] Fork `lamaalrajih/kicad-mcp` as the MCP server base
- [x] Restructure into monorepo (`mcp-server/`, `agent-backend/`, `studio-ui/`, `electron/`)
- [x] Push to GitHub as `kicad-agentic-studio`
- [x] Set up `main` + `develop` branches
- [x] Root `package.json` with workspaces
- [x] CI/CD: release workflow for Mac/Win/Linux builds
- [x] README, ARCHITECTURE.md, ROADMAP.md

---

## Phase 1 — AI Agent Backend

**Goal:** Working chat that talks to Claude/ChatGPT/OpenRouter and can call MCP tools. No UI yet — testable via CLI or API client (Postman/curl).

- [ ] Initialize NestJS project in `agent-backend/`
- [ ] WebSocket gateway for streaming chat responses
- [ ] AI adapter layer: Claude SDK + OpenAI SDK + OpenRouter
- [ ] MCP client: NestJS talks to mcp-server via stdio
- [ ] Basic LangGraph workflow: receive prompt → plan steps → call MCP tools → return result
- [ ] Settings storage: encrypted API key storage per provider
- [ ] Project management: create/open/list git-based KiCad projects

**Deliverable:** `curl` a prompt, get streaming response, MCP tools execute against a KiCad project.

---

## Phase 2 — Schematic Generation

**Goal:** Agent can create circuits from scratch, not just analyze existing ones.

- [ ] New MCP tool: `create_project(name)` — initializes blank KiCad project
- [ ] New MCP tool: `add_component(ref, value, symbol)` — adds component to schematic
- [ ] New MCP tool: `add_wire(start, end)` — connects components
- [ ] New MCP tool: `add_power_symbol(type, position)` — VCC, GND, etc.
- [ ] New MCP tool: `add_net_label(name, position)` — named nets
- [ ] LangGraph workflow: text prompt → component selection → schematic generation → DRC → fix loop
- [ ] Component value calculator: Claude calculates R/C/L values from requirements
- [ ] Component search: query JLCPCB/LCSC for real parts that match specs

**Deliverable:** Type "design a 555 timer LED blinker" → real `.kicad_sch` file generated.

---

## Phase 3 — Simulation + Manufacturing

**Goal:** Validate designs before manufacturing. One-click ordering.

- [ ] ngspice integration in MCP server
  - [ ] Generate SPICE netlist from `.kicad_sch`
  - [ ] Run transient, AC, and DC operating point simulations
  - [ ] Parse ngspice output into structured waveform data
- [ ] New MCP tool: `run_simulation(type, params)` → returns waveform data JSON
- [ ] New MCP tool: `export_gerbers()` → returns path to Gerber zip
- [ ] New MCP tool: `export_bom(format)` → CSV or JSON BOM
- [ ] JLCPCB API: check part availability, get pricing, generate order JSON
- [ ] DigiKey API: alternative sourcing, cross-reference parts
- [ ] Mouser API: pricing and availability check
- [ ] Manufacturing report: cost estimate, lead time, board specifications

**Deliverable:** Agent designs, simulates, and produces manufacturing-ready files with a BOM priced against JLCPCB and DigiKey.

---

## Phase 4 — React Studio UI

**Goal:** The full visual studio. Chat panel + live viewers updating as the agent works.

- [ ] Initialize React + Vite + Tailwind in `studio-ui/`
- [ ] Chat panel with streaming message rendering (markdown support)
- [ ] Schematic viewer: render `.kicad_sch` as interactive SVG
- [ ] PCB layout viewer: render `.kicad_pcb` with layers
- [ ] 3D board preview: Three.js render from PCB geometry
- [ ] Simulation waveform viewer: Recharts/Chart.js with ngspice data
- [ ] File explorer: project files, Gerbers, BOM
- [ ] Design timeline: git commit history shown as design history
- [ ] Manual edit mode: click components in viewer to edit properties

**Deliverable:** Full visual studio running in browser (dev mode).

---

## Phase 5 — Electron Packaging

**Goal:** Ship as a real desktop app. One installer per platform.

- [ ] Initialize Electron in `electron/`
- [ ] Main process: auto-start NestJS backend + MCP server as child processes
- [ ] IPC bridge: Electron ↔ React UI
- [ ] KiCad path detection: auto-find KiCad install on Mac/Win/Linux
- [ ] Electron Builder config: sign + notarize Mac, sign Win, deb/AppImage for Linux
- [ ] Release workflow: GitHub Actions builds all three platforms on version tag
- [ ] Auto-updater: check for new versions on startup

**Deliverable:** `.dmg`, `.exe`, and `.deb` installers on GitHub Releases.

---

## Phase 6 — Setup Wizard + Onboarding

**Goal:** Zero-friction first-run experience.

- [ ] Setup wizard (first launch only):
  - Detect KiCad install path (auto-detect or browse)
  - Choose AI provider (Claude / ChatGPT / OpenRouter)
  - Enter API key (stored encrypted)
  - Test connection: run a quick API call to verify
  - Create or open first project
- [ ] AI skill level detection: agent adapts explanations based on how user writes
- [ ] Example project templates: buck converter, Arduino shield, sensor node, LoRa node
- [ ] In-app docs: searchable component encyclopedia, design tips

**Deliverable:** Clean first-run experience. New user goes from install to first generated schematic in under 5 minutes.

---

## Future (Post-MVP)

These are planned but not yet scoped into a specific phase:

- **Voice input** — Whisper STT so you can design by talking
- **PCB auto-routing** — Agent routes traces automatically using FreeRouting integration
- **Self-healing hardware** — Monitor real hardware, detect anomalies, suggest fixes
- **Multi-board projects** — Design systems with multiple interconnected PCBs
- **Collaborative mode** — Share projects via git remote, multi-user editing
- **Custom component library** — Add your own symbols and footprints, agent learns them
- **Import existing projects** — Open any `.kicad_sch` and continue designing with AI help

---

## Version History

| Version | Phase | Date |
|---------|-------|------|
| 0.1.0 | Phase 0 complete | May 2026 |
