import { useState } from "react";
import { Play, AlertCircle, Zap, Activity } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ScrollArea } from "@/components/ui/scroll-area";
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell,
} from "recharts";
import type { SimulationResult } from "../types";

interface SimulationPanelProps {
  schematicPath: string | null;
  backendUrl: string;
}

const CHART_COLORS = [
  "var(--color-chart-1)",
  "var(--color-chart-2)",
  "var(--color-chart-3)",
  "var(--color-chart-4)",
  "var(--color-chart-5)",
];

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
          args: { schematic_path: schematicPath, analysis_type: "op", supply_voltage: parseFloat(voltage) || 5 },
        }),
      });
      const data = (await res.json()) as SimulationResult & { error?: string };
      if (data.success) setResult(data);
      else setError(data.error ?? "Simulation failed");
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }

  const voltageData = result
    ? Object.entries(result.node_voltages).map(([node, v]) => ({ node, voltage: +v.toFixed(3) }))
    : [];

  return (
    <ScrollArea className="h-full">
      <div className="p-4 space-y-4">
        {/* Controls */}
        <div className="flex items-center gap-2">
          <div className="flex items-center gap-2 bg-muted rounded-lg px-3 h-9 text-sm">
            <span className="text-muted-foreground text-xs">VCC</span>
            <Input
              type="number"
              value={voltage}
              onChange={(e) => setVoltage(e.target.value)}
              className="w-14 h-6 border-0 bg-transparent p-0 text-sm focus-visible:ring-0"
              min="0" max="48" step="0.1"
            />
            <span className="text-muted-foreground text-xs">V</span>
          </div>
          <Button
            size="sm"
            onClick={() => void runSim()}
            disabled={loading || !schematicPath}
            className="gap-1.5"
          >
            {loading
              ? <><div className="w-3 h-3 border-2 border-current border-t-transparent rounded-full animate-spin" /> Running…</>
              : <><Play size={13} /> Run OP</>
            }
          </Button>
          {!schematicPath && (
            <Badge variant="outline" className="text-muted-foreground text-xs">No schematic open</Badge>
          )}
        </div>

        {/* Error */}
        {error && (
          <div className="flex items-start gap-2 p-3 rounded-lg bg-destructive/10 border border-destructive/20 text-destructive text-sm">
            <AlertCircle size={14} className="mt-0.5 shrink-0" />
            {error}
          </div>
        )}

        {/* Empty state */}
        {!result && !loading && !error && (
          <div className="flex flex-col items-center justify-center py-16 gap-3 text-muted-foreground">
            <Activity size={32} className="opacity-30" />
            <p className="text-sm">Run a simulation to see results</p>
          </div>
        )}

        {/* Results */}
        {result && (
          <div className="space-y-4">
            {/* Metric cards */}
            <div className="grid grid-cols-3 gap-3">
              <Card>
                <CardHeader className="pb-1 pt-3 px-3">
                  <CardTitle className="text-xs text-muted-foreground font-normal flex items-center gap-1">
                    <Zap size={11} /> Supply
                  </CardTitle>
                </CardHeader>
                <CardContent className="px-3 pb-3">
                  <p className="text-xl font-bold text-primary">{result.supply_voltage_V}V</p>
                </CardContent>
              </Card>
              <Card>
                <CardHeader className="pb-1 pt-3 px-3">
                  <CardTitle className="text-xs text-muted-foreground font-normal">Current</CardTitle>
                </CardHeader>
                <CardContent className="px-3 pb-3">
                  <p className="text-xl font-bold text-chart-2">
                    {result.metrics.total_current_mA != null
                      ? `${result.metrics.total_current_mA.toFixed(2)} mA`
                      : "—"}
                  </p>
                </CardContent>
              </Card>
              <Card>
                <CardHeader className="pb-1 pt-3 px-3">
                  <CardTitle className="text-xs text-muted-foreground font-normal">Power</CardTitle>
                </CardHeader>
                <CardContent className="px-3 pb-3">
                  <p className="text-xl font-bold text-chart-3">
                    {result.metrics.power_mW != null
                      ? `${result.metrics.power_mW.toFixed(2)} mW`
                      : "—"}
                  </p>
                </CardContent>
              </Card>
            </div>

            {/* Node voltage chart */}
            {voltageData.length > 0 && (
              <Card>
                <CardHeader className="pb-2 pt-3 px-4">
                  <CardTitle className="text-xs text-muted-foreground font-normal">Node Voltages</CardTitle>
                </CardHeader>
                <CardContent className="px-4 pb-4">
                  <ResponsiveContainer width="100%" height={140}>
                    <BarChart data={voltageData} margin={{ top: 4, right: 4, bottom: 0, left: -16 }}>
                      <XAxis dataKey="node" tick={{ fontSize: 11, fill: "var(--color-muted-foreground)" }} />
                      <YAxis tick={{ fontSize: 11, fill: "var(--color-muted-foreground)" }} />
                      <Tooltip
                        contentStyle={{
                          background: "var(--color-card)",
                          border: "1px solid var(--color-border)",
                          borderRadius: "8px",
                          fontSize: 12,
                        }}
                        formatter={(v) => [`${v} V`, "Voltage"]}
                      />
                      <Bar dataKey="voltage" radius={[4, 4, 0, 0]}>
                        {voltageData.map((_, i) => (
                          <Cell key={i} fill={CHART_COLORS[i % CHART_COLORS.length]} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </CardContent>
              </Card>
            )}

            {/* Warnings */}
            {result.warnings.length > 0 && (
              <Card className="border-warning/20 bg-warning/5">
                <CardContent className="px-4 py-3 space-y-1">
                  <p className="text-xs font-medium text-warning">Warnings</p>
                  {result.warnings.map((w, i) => (
                    <p key={i} className="text-xs text-muted-foreground">{w}</p>
                  ))}
                </CardContent>
              </Card>
            )}
          </div>
        )}
      </div>
    </ScrollArea>
  );
}
