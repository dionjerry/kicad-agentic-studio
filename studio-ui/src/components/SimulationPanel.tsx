import { useState } from "react";
import { Play, AlertCircle } from "lucide-react";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell } from "recharts";
import type { SimulationResult } from "../types";

interface SimulationPanelProps {
  schematicPath: string | null;
  backendUrl: string;
}

export function SimulationPanel({ schematicPath, backendUrl }: SimulationPanelProps) {
  const [result, setResult] = useState<SimulationResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [voltage, setVoltage] = useState("5");

  async function runSim() {
    if (!schematicPath) return;
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${backendUrl}/api/mcp/tool`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          tool: "simulate_circuit",
          args: {
            schematic_path: schematicPath,
            analysis_type: "op",
            supply_voltage: parseFloat(voltage) || 5,
          },
        }),
      });
      const data = (await res.json()) as SimulationResult;
      if (data.success) {
        setResult(data);
      } else {
        setError((data as unknown as { error: string }).error ?? "Simulation failed");
      }
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }

  const voltageData = result
    ? Object.entries(result.node_voltages).map(([node, v]) => ({ node, voltage: +v.toFixed(3) }))
    : [];

  const COLORS = ["#6366f1", "#818cf8", "#a5b4fc", "#c7d2fe"];

  return (
    <div className="flex flex-col h-full p-4 gap-4">
      {/* Controls */}
      <div className="flex items-center gap-3">
        <div className="flex items-center gap-2 bg-zinc-800 rounded-lg px-3 py-1.5">
          <span className="text-xs text-zinc-500">VCC</span>
          <input
            type="number"
            value={voltage}
            onChange={(e) => setVoltage(e.target.value)}
            className="w-14 bg-transparent text-sm text-zinc-200 focus:outline-none"
            min="0"
            max="48"
            step="0.1"
          />
          <span className="text-xs text-zinc-500">V</span>
        </div>
        <button
          onClick={() => void runSim()}
          disabled={loading || !schematicPath}
          className="flex items-center gap-2 px-4 py-1.5 bg-indigo-600 hover:bg-indigo-500 disabled:bg-zinc-800 disabled:text-zinc-600 text-white text-sm rounded-lg transition-colors"
        >
          {loading ? (
            <div className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
          ) : (
            <Play size={13} />
          )}
          {loading ? "Running…" : "Run OP"}
        </button>
      </div>

      {/* Error */}
      {error && (
        <div className="flex items-start gap-2 px-3 py-2 bg-red-900/20 border border-red-800/50 rounded-lg text-xs text-red-400">
          <AlertCircle size={13} className="mt-0.5 shrink-0" />
          {error}
        </div>
      )}

      {/* Empty state */}
      {!result && !loading && !error && (
        <div className="flex-1 flex flex-col items-center justify-center text-zinc-700 gap-2">
          <Play size={28} />
          <p className="text-sm">Run a simulation to see results</p>
        </div>
      )}

      {/* Results */}
      {result && (
        <div className="flex-1 flex flex-col gap-4 overflow-y-auto">
          {/* Metrics */}
          <div className="grid grid-cols-3 gap-3">
            <div className="bg-zinc-800 rounded-xl p-3">
              <p className="text-xs text-zinc-500 mb-1">Supply</p>
              <p className="text-lg font-bold text-indigo-400">{result.supply_voltage_V}V</p>
            </div>
            <div className="bg-zinc-800 rounded-xl p-3">
              <p className="text-xs text-zinc-500 mb-1">Current</p>
              <p className="text-lg font-bold text-green-400">
                {result.metrics.total_current_mA?.toFixed(2) ?? "—"} mA
              </p>
            </div>
            <div className="bg-zinc-800 rounded-xl p-3">
              <p className="text-xs text-zinc-500 mb-1">Power</p>
              <p className="text-lg font-bold text-yellow-400">
                {result.metrics.power_mW?.toFixed(2) ?? "—"} mW
              </p>
            </div>
          </div>

          {/* Node voltages chart */}
          {voltageData.length > 0 && (
            <div className="bg-zinc-800 rounded-xl p-3">
              <p className="text-xs text-zinc-500 mb-3">Node Voltages</p>
              <ResponsiveContainer width="100%" height={120}>
                <BarChart data={voltageData} margin={{ top: 0, right: 0, bottom: 0, left: -20 }}>
                  <XAxis dataKey="node" tick={{ fontSize: 10, fill: "#71717a" }} />
                  <YAxis tick={{ fontSize: 10, fill: "#71717a" }} />
                  <Tooltip
                    contentStyle={{ background: "#18181b", border: "1px solid #3f3f46", fontSize: 12 }}
                    formatter={(v) => [`${v} V`, "Voltage"]}
                  />
                  <Bar dataKey="voltage" radius={[4, 4, 0, 0]}>
                    {voltageData.map((_, i) => (
                      <Cell key={i} fill={COLORS[i % COLORS.length]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}

          {/* Warnings */}
          {result.warnings.length > 0 && (
            <div className="bg-yellow-900/20 border border-yellow-800/50 rounded-xl p-3">
              <p className="text-xs text-yellow-500 font-medium mb-1">Warnings</p>
              {result.warnings.map((w, i) => (
                <p key={i} className="text-xs text-yellow-600">{w}</p>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
