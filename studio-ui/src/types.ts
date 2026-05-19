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

export interface SimulationResult {
  success: boolean;
  analysis_type: string;
  supply_voltage_V: number;
  node_voltages: Record<string, number>;
  currents_A: Record<string, number>;
  metrics: {
    total_current_mA?: number;
    power_mW?: number;
  };
  warnings: string[];
  waveform_data?: Record<string, number>[];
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
