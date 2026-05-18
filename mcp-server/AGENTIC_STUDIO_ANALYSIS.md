# KiCad Agentic Studio - Repository Analysis

## What's Already Built ✅

The `lamaalrajih/kicad-mcp` base provides solid foundations:

### Tools Available (7 modules):
1. **project_tools.py** - Project management (list, open, examine projects)
2. **analysis_tools.py** - PCB design analysis (component density, insights)
3. **netlist_tools.py** - Extract & analyze component connections
4. **bom_tools.py** - Bill of Materials creation and analysis
5. **drc_tools.py** - Design Rule Checking via KiCad CLI
6. **export_tools.py** - Export functionality (thumbnails, reports)
7. **pattern_tools.py** - Identify circuit patterns (buck, boost, linear regulators)
8. **validation_tools.py** - Design validation

### Resources (Read-only data):
- Project listing and metadata
- File resources
- DRC results
- BOM data
- Netlist information
- Pattern analysis

### Prompts:
- Pre-defined templates for common tasks
- Pattern recognition prompts
- BOM analysis prompts
- DRC troubleshooting prompts

---

## What's MISSING ❌

These are critical gaps that we need to build for the agentic studio:

### 1. **Schematic Generation** (MAJOR)
- [ ] Generate schematics from natural language descriptions
- [ ] Place components programmatically in the schematic
- [ ] Create nets and connections between components
- [ ] Handle symbol selection and library management
- **Why missing**: KiCad's Python API for schematic editing is limited. Need custom wrapper.

### 2. **PCB Layout & Routing** (MAJOR)
- [ ] Automatic component placement on PCB
- [ ] Automatic trace routing (or integration with freerouting)
- [ ] Layer management and via placement
- [ ] Constraint definition (trace width, clearance, impedance)
- **Why missing**: Requires deep KiCad internals knowledge.

### 3. **Simulation Integration** (CRITICAL)
- [ ] Run ngspice simulations headlessly
- [ ] Validate designs before manufacturing
- [ ] Power consumption analysis
- [ ] Thermal analysis
- [ ] Generate SPICE netlists from KiCad schematics
- **Why missing**: Not in current MCP scope.

### 4. **Component Management** (IMPORTANT)
- [ ] Search component databases (LCSC, DigiKey, etc.)
- [ ] Get real-time pricing and availability
- [ ] Match component specs to design requirements
- [ ] Handle component variants and alternatives
- **Why missing**: Requires external API integrations.

### 5. **Manufacturing Exports** (IMPORTANT)
- [ ] Gerber file generation with validation
- [ ] Drill file generation
- [ ] Assembly drawings
- [ ] Pick & place files (PnP)
- [ ] JLCPCB integration (upload, pricing, ordering)
- **Partial**: export_tools.py exists but incomplete.

### 6. **Chat/Voice Interface** (UI/UX)
- [ ] Web-based chat UI (React/Vue)
- [ ] Real-time streaming responses
- [ ] Live PCB viewer (3D/2D)
- [ ] File browser/explorer
- [ ] Design visualization
- **Why missing**: Not relevant for MCP server.

### 7. **Multi-Model LLM Support** (BACKEND)
- [ ] Claude API integration
- [ ] OpenRouter API support (free models)
- [ ] ChatGPT API support
- [ ] Model abstraction layer
- [ ] Cost optimization (pick cheapest model per task)
- **Why missing**: This is a new orchestration layer we're building.

---

## What to Fork vs Build Fresh

### Fork & Extend (Don't rewrite):
- ✅ **server.py** - Keep MCP server structure
- ✅ **resources/** - Reuse project/file/DRC resources
- ✅ **tools/project_tools.py** - Keep as-is
- ✅ **tools/analysis_tools.py** - Keep as-is
- ✅ **tools/bom_tools.py** - Enhance (add LCSC integration)
- ✅ **tools/drc_tools.py** - Keep as-is
- ✅ **tools/export_tools.py** - Extend (add Gerber/manufacturing)
- ✅ **tools/netlist_tools.py** - Keep as-is
- ✅ **tools/pattern_tools.py** - Keep as-is

### Build Fresh:
- 🆕 **tools/schematic_generation.py** - Generate schematics from prompts
- 🆕 **tools/component_placement.py** - PCB layout automation
- 🆕 **tools/routing.py** - Trace routing (integrate freerouting)
- 🆕 **tools/simulation.py** - ngspice integration
- 🆕 **tools/component_search.py** - Database queries + pricing
- 🆕 **tools/manufacturing.py** - Complete Gerber/JLCPCB exports
- 🆕 **backend/orchestration.py** - NestJS middleware (separate repo)
- 🆕 **backend/lm_adapter.py** - Claude + OpenRouter + ChatGPT abstraction
- 🆕 **frontend/** - React chat + PCB viewer (separate repo)

---

## Recommended Build Order

### Phase 1: Foundation (Weeks 1-2)
1. Set up NestJS backend with LangGraph orchestration
2. Create multi-model LLM adapter (Claude, OpenRouter, ChatGPT)
3. Implement streaming chat API
4. Basic React frontend (chat input, responses)

### Phase 2: Design Generation (Weeks 3-4)
5. Implement schematic generation tools
6. Add component placement automation
7. Integrate routing (freerouting or KiCad router)

### Phase 3: Validation & Manufacturing (Weeks 5-6)
8. Integrate ngspice for simulation
9. Add component database + LCSC pricing
10. Complete manufacturing export (Gerber, JLCPCB)

### Phase 4: UI Polish (Week 7)
11. Real-time PCB 3D viewer
12. Design visualization during generation
13. File explorer + export management

---

## Technical Challenges

| Challenge | Solution |
|-----------|----------|
| KiCad schematic editing API limited | Custom Python wrapper around KiCad CLI + direct file modification |
| PCB routing is complex | Use freerouting.org API or integrate KiCad's built-in router |
| ngspice integration | Run headless, parse SPICE output, validate against specs |
| Real-time component pricing | Cache LCSC/DigiKey API responses, refresh hourly |
| Multi-model cost optimization | Route simple tasks to free models, complex to Claude |

---

## Success Criteria for MVP

User says: "Design a 5V to 3.3V buck converter"

✅ Agent generates complete schematic
✅ Components placed on PCB
✅ Simulation validates efficiency > 90%
✅ DRC passes with no violations
✅ Gerber files ready for JLCPCB
✅ BOM with pricing ($2-5 range)
✅ All done in < 2 minutes via chat

---

## Next Steps

1. **Initialize NestJS backend** with LangGraph
2. **Implement LLM adapter** for multi-model support
3. **Create Claude tool definitions** for each KiCad MCP tool
4. **Wire up streaming chat** endpoint
5. **Build React frontend** with chat interface
