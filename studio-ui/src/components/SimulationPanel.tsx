import { useState } from "react";
import { Play, AlertCircle, Zap, Activity, TrendingUp, Clock, Waves } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ScrollArea } from "@/components/ui/scroll-area";
import { cn } from "@/lib/utils";
import {
  BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell,
  LineChart, Line, CartesianGrid, Legend,
} from "recharts";
import type { SimulationResult } from "../types";

interface SimulationPanelProps {
  schematicPath: string | null;
  backendUrl: string;
}

type AnalysisType = "op" | "dc" | "ac" | "tran";

const ANALYSIS_TYPES: { id: AnalysisType; label: string; icon: React.FC<{ size?: number; className?: string }>; desc: string }[] = [
  { id: "op",   label: "OP",         icon: Zap,       desc: "Operating point" },
  { id: "dc",   label: "DC",         icon: TrendingUp, desc: "DC sweep" },
  { id: "ac",   label: "AC",         icon: Waves,     desc: "AC analysis" },
  { id: "tran", label: "Transient",  icon: Clock,     desc: "Time domain" },
];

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
  const [analysisType, setAnalysisType] = useState<AnalysisType>("op");

  // OP params
  const [voltage, setVoltage] = useState("5");
  // DC params
  const [dcStart, setDcStart]   = useState("0");
  const [dcStop, setDcStop]     = useState("5");
  const [dcStep, setDcStep]     = useState("0.1");
  // AC params
  const [acFstart, setAcFstart] = useState("1k");
  const [acFstop, setAcFstop]   = useState("1meg");
  // Transient params
  const [tranStop, setTranStop] = useState("1m");
  const [tranStep, setTranStep] = useState("10u");

  async function runSim() {
    if (!schematicPath) return;
    setLoading(true);
    setError(null);
    setResult(null);
    try {
      const baseArgs = { schematic_path: schematicPath, analysis_type: analysisType };
      const typeArgs: Record<string, unknown> = {};
      if (analysisType === "op")   { typeArgs.supply_voltage = parseFloat(voltage) || 5; }
      if (analysisType === "dc")   { typeArgs.dc_start = dcStart; typeArgs.dc_stop = dcStop; typeArgs.dc_step = dcStep; }
      if (analysisType === "ac")   { typeArgs.ac_fstart = acFstart; typeArgs.ac_fstop = acFstop; }
      if (analysisType === "tran") { typeArgs.tran_stop = tranStop; typeArgs.tran_step = tranStep; }

      const res = await fetch(`${backendUrl}/api/mcp/tool`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tool: "simulate_circuit", args: { ...baseArgs, ...typeArgs } }),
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
    ? Object.entries(result.node_voltages ?? {}).map(([node, v]) => ({ node, voltage: +v.toFixed(3) }))
    : [];

  // For transient / AC results (waveform data if available)
  const waveformData = result?.waveform_data ?? null;

  return (
    <ScrollArea className="h-full">
      <div className="p-4 space-y-4">

        {/* Analysis type selector */}
        <div className="flex gap-1.5">
          {ANALYSIS_TYPES.map(({ id, label, icon: Icon, desc }) => (
            <button
              key={id}
              onClick={() => { setAnalysisType(id); setResult(null); setError(null); }}
              title={desc}
              className={cn(
                "flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors border",
                analysisType === id
                  ? "bg-primary text-primary-foreground border-transparent"
                  : "bg-muted/40 text-muted-foreground border-border/50 hover:bg-muted hover:text-foreground"
              )}
            >
              <Icon size={11} />
              {label}
            </button>
          ))}
        </div>

        {/* Per-analysis params */}
        <div className="flex items-center gap-2 flex-wrap">
          {analysisType === "op" && (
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
          )}

          {analysisType === "dc" && (
            <>
              <ParamInput label="Start" value={dcStart} onChange={setDcStart} unit="V" width="w-16" />
              <ParamInput label="Stop"  value={dcStop}  onChange={setDcStop}  unit="V" width="w-16" />
              <ParamInput label="Step"  value={dcStep}  onChange={setDcStep}  unit="V" width="w-16" />
            </>
          )}

          {analysisType === "ac" && (
            <>
              <ParamInput label="F start" value={acFstart} onChange={setAcFstart} unit="Hz" width="w-20" />
              <ParamInput label="F stop"  value={acFstop}  onChange={setAcFstop}  unit="Hz" width="w-20" />
            </>
          )}

          {analysisType === "tran" && (
            <>
              <ParamInput label="Stop" value={tranStop} onChange={setTranStop} unit="s" width="w-20" />
              <ParamInput label="Step" value={tranStep} onChange={setTranStep} unit="s" width="w-20" />
            </>
          )}

          <Button
            size="sm"
            onClick={() => void runSim()}
            disabled={loading || !schematicPath}
            className="gap-1.5"
          >
            {loading
              ? <><div className="w-3 h-3 border-2 border-current border-t-transparent rounded-full animate-spin" /> Running…</>
              : <><Play size={13} /> Run {ANALYSIS_TYPES.find(a => a.id === analysisType)?.label}</>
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
            <p className="text-xs opacity-60">
              {analysisType === "op"   && "Computes DC operating point voltages and currents"}
              {analysisType === "dc"   && "Sweeps supply voltage and measures response"}
              {analysisType === "ac"   && "Frequency response from Fstart to Fstop"}
              {analysisType === "tran" && "Time-domain simulation of circuit behavior"}
            </p>
          </div>
        )}

        {/* Results */}
        {result && (
          <div className="space-y-4">
            {/* Metric cards */}
            <div className="grid grid-cols-3 gap-3">
              <MetricCard icon={<Zap size={11} />} label="Supply" value={`${result.supply_voltage_V}V`} color="text-primary" />
              <MetricCard
                label="Current"
                value={result.metrics?.total_current_mA != null ? `${result.metrics.total_current_mA.toFixed(2)} mA` : "—"}
                color="text-chart-2"
              />
              <MetricCard
                label="Power"
                value={result.metrics?.power_mW != null ? `${result.metrics.power_mW.toFixed(2)} mW` : "—"}
                color="text-chart-3"
              />
            </div>

            {/* Node voltage bar chart (OP / DC) */}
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
                        contentStyle={{ background: "var(--color-card)", border: "1px solid var(--color-border)", borderRadius: "8px", fontSize: 12 }}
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

            {/* Waveform line chart (transient / AC) */}
            {waveformData && Array.isArray(waveformData) && waveformData.length > 0 && (
              <Card>
                <CardHeader className="pb-2 pt-3 px-4">
                  <CardTitle className="text-xs text-muted-foreground font-normal">Waveform</CardTitle>
                </CardHeader>
                <CardContent className="px-4 pb-4">
                  <ResponsiveContainer width="100%" height={160}>
                    <LineChart data={waveformData} margin={{ top: 4, right: 4, bottom: 0, left: -16 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
                      <XAxis dataKey="t" tick={{ fontSize: 10, fill: "var(--color-muted-foreground)" }} />
                      <YAxis tick={{ fontSize: 10, fill: "var(--color-muted-foreground)" }} />
                      <Tooltip
                        contentStyle={{ background: "var(--color-card)", border: "1px solid var(--color-border)", borderRadius: "8px", fontSize: 11 }}
                      />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      {Object.keys(waveformData[0]).filter(k => k !== "t").map((key, i) => (
                        <Line key={key} type="monotone" dataKey={key} stroke={CHART_COLORS[i % CHART_COLORS.length]} dot={false} strokeWidth={1.5} />
                      ))}
                    </LineChart>
                  </ResponsiveContainer>
                </CardContent>
              </Card>
            )}

            {/* Warnings */}
            {result.warnings?.length > 0 && (
              <Card className="border-yellow-500/20 bg-yellow-500/5">
                <CardContent className="px-4 py-3 space-y-1">
                  <p className="text-xs font-medium text-yellow-500">Warnings</p>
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

function ParamInput({
  label, value, onChange, unit, width,
}: {
  label: string; value: string; onChange: (v: string) => void; unit: string; width: string;
}) {
  return (
    <div className="flex items-center gap-1.5 bg-muted rounded-lg px-3 h-9 text-sm">
      <span className="text-muted-foreground text-xs shrink-0">{label}</span>
      <Input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className={`${width} h-6 border-0 bg-transparent p-0 text-sm focus-visible:ring-0`}
      />
      <span className="text-muted-foreground text-xs shrink-0">{unit}</span>
    </div>
  );
}

function MetricCard({
  icon, label, value, color,
}: {
  icon?: React.ReactNode; label: string; value: string; color: string;
}) {
  return (
    <Card>
      <CardHeader className="pb-1 pt-3 px-3">
        <CardTitle className="text-xs text-muted-foreground font-normal flex items-center gap-1">
          {icon}
          {label}
        </CardTitle>
      </CardHeader>
      <CardContent className="px-3 pb-3">
        <p className={`text-xl font-bold ${color}`}>{value}</p>
      </CardContent>
    </Card>
  );
}
