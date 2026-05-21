export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: number;
  thinking?: string;
  toolCalls?: ToolCall[];
}

export interface ToolCall {
  id: string;
  name: string;
  status: "pending" | "executing" | "done" | "error";
  result: Record<string, unknown>;
}

export interface Project {
  name: string;
  path: string;
  schematicPath?: string;
  pcbPath?: string;
}

export interface StressEntry {
  component: string;
  value: string;
  status: "pass" | "warn" | "fail";
  detail: string;
}

export interface BatteryEstimate {
  battery_type: string;
  capacity_mAh?: number;
  current_draw_mA?: number;
  estimated_hours?: number;
  estimated_days?: number;
  hours?: number | null;
  note?: string;
}

export interface ReferenceDesign {
  name: string;
  match_score: number;
  description: string;
  matched_types: string[];
  extra_types: string[];
}

export interface FaultResult {
  component: string;
  fault_mode: "open" | "short";
  node_voltages: Record<string, number>;
  currents_A: Record<string, number>;
  sim_ok: boolean;
}

export interface SimulationResult {
  success: boolean;
  analysis_type: string;
  supply_voltage_V: number;
  components_simulated?: number;
  components?: { reference: string; value: string; lib_id: string }[];
  node_voltages: Record<string, number>;
  currents_A: Record<string, number>;
  metrics: {
    total_current_mA?: number;
    power_mW?: number;
  };
  waveform_data?: Record<string, number>[];
  overall_status: "pass" | "warn" | "fail";
  stress_table: StressEntry[];
  battery_estimate?: BatteryEstimate;
  reference_design?: ReferenceDesign | null;
  fault_results: FaultResult[];
  ai_estimated: boolean;
  ngspice_available: boolean;
  kicad_cli_available: boolean;
  warnings: string[];
  netlist?: string;
  error?: string;
}

export interface BomEntry {
  reference: string;
  value: string;
  lib_id: string;
  footprint: string;
  lcsc_part: string | null;
  price_usd: number | null;
  in_stock: boolean | null;
  datasheet: string | null;
  lcsc_url?: string;
}

export type PanelId = "schematic" | "pcb" | "3d" | "simulation" | "bom";

export interface AppSettings {
  apiProvider: "claude" | "openai" | "openrouter";
  apiKey: string;
  model: string;
  agentBackendUrl: string;
  githubToken?: string;
}
