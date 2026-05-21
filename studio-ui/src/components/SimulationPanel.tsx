import { useState } from "react";
import {
  Play, AlertCircle, Zap, Activity, TrendingUp, Clock, Waves,
  Battery, ChevronDown, ChevronRight, ShieldAlert, Cpu, FlaskConical,
} from "lucide-react";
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
import type { SimulationResult, StressEntry, FaultResult } from "../types";

interface SimulationPanelProps {
  schematicPath: string | null;
  backendUrl: string;
}

type AnalysisType = "op" | "dc" | "ac" | "tran";

const ANALYSIS_TYPES: {
  id: AnalysisType;
  label: string;
  icon: React.FC<{ size?: number; className?: string }>;
  desc: string;
}[] = [
  { id: "op",   label: "OP",        icon: Zap,        desc: "Operating point" },
  { id: "dc",   label: "DC",        icon: TrendingUp, desc: "DC sweep" },
  { id: "ac",   label: "AC",        icon: Waves,      desc: "Frequency response" },
  { id: "tran", label: "Transient", icon: Clock,      desc: "Time domain" },
];

const BATTERY_TYPES = ["CR2032", "AA", "AAA", "9V", "18650", "LiPo"];

const CHART_COLORS = [
  "var(--color-chart-1)",
  "var(--color-chart-2)",
  "var(--color-chart-3)",
  "var(--color-chart-4)",
  "var(--color-chart-5)",
];

const STATUS_STYLES = {
  pass: { badge: "bg-emerald-500/15 text-emerald-400 border-emerald-500/30", dot: "bg-emerald-400" },
  warn: { badge: "bg-yellow-500/15 text-yellow-400 border-yellow-500/30",   dot: "bg-yellow-400"  },
  fail: { badge: "bg-red-500/15 text-red-400 border-red-500/30",            dot: "bg-red-400"     },
};

export function SimulationPanel({ schematicPath, backendUrl }: SimulationPanelProps) {
  const [result, setResult]         = useState<SimulationResult | null>(null);
  const [loading, setLoading]       = useState(false);
  const [error, setError]           = useState<string | null>(null);
  const [analysisType, setAnalysis] = useState<AnalysisType>("op");
  const [batteryType, setBattery]   = useState("CR2032");
  const [runFaults, setRunFaults]   = useState(false);
  const [faultsOpen, setFaultsOpen] = useState(false);
  const [netlistOpen, setNetlistOpen] = useState(false);

  // Analysis params
  const [voltage,  setVoltage]  = useState("5");
  const [dcStart,  setDcStart]  = useState("0");
  const [dcStop,   setDcStop]   = useState("5");
  const [dcStep,   setDcStep]   = useState("0.1");
  const [acFstart, setAcFstart] = useState("1k");
  const [acFstop,  setAcFstop]  = useState("1meg");
  const [tranStop, setTranStop] = useState("1m");
  const [tranStep, setTranStep] = useState("10u");

  async function runSim() {
    if (!schematicPath) return;
    setLoading(true);
    setError(null);
    setResult(null);
    setFaultsOpen(false);
    try {
      const args: Record<string, unknown> = {
        schematic_path: schematicPath,
        analysis_type: analysisType,
        battery_type: batteryType,
        run_fault_analysis: runFaults,
      };
      if (analysisType === "op")   args.supply_voltage = parseFloat(voltage) || 5;
      if (analysisType === "dc")   Object.assign(args, { dc_start: dcStart, dc_stop: dcStop, dc_step: dcStep });
      if (analysisType === "ac")   Object.assign(args, { ac_fstart: acFstart, ac_fstop: acFstop });
      if (analysisType === "tran") Object.assign(args, { tran_stop: tranStop, tran_step: tranStep });

      const res = await fetch(`${backendUrl}/api/mcp/tool`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tool: "simulate_circuit", args }),
      });
      const data = (await res.json()) as SimulationResult;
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

  const waveformData = result?.waveform_data ?? null;

  return (
    <ScrollArea className="h-full">
      <div className="p-4 space-y-4">

        {/* Analysis type tabs */}
        <div className="flex gap-1.5 flex-wrap">
          {ANALYSIS_TYPES.map(({ id, label, icon: Icon, desc }) => (
            <button
              key={id}
              onClick={() => { setAnalysis(id); setResult(null); setError(null); }}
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

        {/* Parameters row */}
        <div className="flex items-center gap-2 flex-wrap">
          {analysisType === "op" && (
            <ParamInput label="VCC" value={voltage} onChange={setVoltage} unit="V" width="w-14" />
          )}
          {analysisType === "dc" && (
            <>
              <ParamInput label="Start" value={dcStart} onChange={setDcStart} unit="V" width="w-14" />
              <ParamInput label="Stop"  value={dcStop}  onChange={setDcStop}  unit="V" width="w-14" />
              <ParamInput label="Step"  value={dcStep}  onChange={setDcStep}  unit="V" width="w-14" />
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
        </div>

        {/* Options row */}
        <div className="flex items-center gap-3 flex-wrap">
          {/* Battery type */}
          <div className="flex items-center gap-1.5 bg-muted/40 rounded-lg px-3 h-8 border border-border/50">
            <Battery size={11} className="text-muted-foreground" />
            <span className="text-xs text-muted-foreground">Battery</span>
            <select
              value={batteryType}
              onChange={(e) => setBattery(e.target.value)}
              className="bg-transparent text-xs text-foreground border-0 focus:outline-none cursor-pointer"
            >
              {BATTERY_TYPES.map(b => <option key={b} value={b}>{b}</option>)}
            </select>
          </div>

          {/* Fault analysis toggle */}
          <label className="flex items-center gap-1.5 cursor-pointer text-xs text-muted-foreground select-none">
            <input
              type="checkbox"
              checked={runFaults}
              onChange={(e) => setRunFaults(e.target.checked)}
              className="rounded border-border w-3 h-3 accent-primary"
            />
            <ShieldAlert size={11} />
            Fault injection
          </label>

          <Button
            size="sm"
            onClick={() => void runSim()}
            disabled={loading || !schematicPath}
            className="gap-1.5 ml-auto"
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

            {/* AI Estimated disclaimer */}
            {result.ai_estimated && (
              <div className="flex items-center gap-2 p-2.5 rounded-lg bg-blue-500/10 border border-blue-500/20 text-blue-400 text-xs">
                <FlaskConical size={13} className="shrink-0" />
                AI-estimated results — install ngspice for accurate simulation
              </div>
            )}

            {/* Overall verdict */}
            {result.overall_status && (
              <VerdictCard status={result.overall_status} result={result} />
            )}

            {/* Top metrics */}
            <div className="grid grid-cols-3 gap-3">
              <MetricCard icon={<Zap size={11} />} label="Supply" value={`${result.supply_voltage_V}V`} color="text-primary" />
              <MetricCard
                label="Current"
                value={result.metrics?.total_current_mA != null
                  ? `${result.metrics.total_current_mA.toFixed(2)} mA`
                  : "—"}
                color="text-chart-2"
              />
              <MetricCard
                label="Power"
                value={result.metrics?.power_mW != null
                  ? `${result.metrics.power_mW.toFixed(2)} mW`
                  : "—"}
                color="text-chart-3"
              />
            </div>

            {/* Component stress table */}
            {result.stress_table?.length > 0 && (
              <StressTable entries={result.stress_table} />
            )}

            {/* Node voltages bar chart */}
            {voltageData.length > 0 && (
              <Card>
                <CardHeader className="pb-2 pt-3 px-4">
                  <CardTitle className="text-xs text-muted-foreground font-normal">Node Voltages (V)</CardTitle>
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
                  <ResponsiveContainer width="100%" height={180}>
                    <LineChart data={waveformData} margin={{ top: 4, right: 4, bottom: 0, left: -16 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
                      <XAxis dataKey="t" tick={{ fontSize: 10, fill: "var(--color-muted-foreground)" }} />
                      <YAxis tick={{ fontSize: 10, fill: "var(--color-muted-foreground)" }} />
                      <Tooltip
                        contentStyle={{ background: "var(--color-card)", border: "1px solid var(--color-border)", borderRadius: "8px", fontSize: 11 }}
                      />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      {Object.keys(waveformData[0]).filter(k => k !== "t").map((key, i) => (
                        <Line key={key} type="monotone" dataKey={key}
                          stroke={CHART_COLORS[i % CHART_COLORS.length]}
                          dot={false} strokeWidth={1.5}
                        />
                      ))}
                    </LineChart>
                  </ResponsiveContainer>
                </CardContent>
              </Card>
            )}

            {/* Battery life + Reference design side by side */}
            <div className="grid grid-cols-2 gap-3">
              {result.battery_estimate && (
                <BatteryCard estimate={result.battery_estimate} />
              )}
              {result.reference_design && (
                <ReferenceDesignCard design={result.reference_design} />
              )}
            </div>

            {/* Fault injection results (collapsible) */}
            {result.fault_results?.length > 0 && (
              <Card>
                <button
                  className="w-full flex items-center justify-between px-4 py-3"
                  onClick={() => setFaultsOpen(v => !v)}
                >
                  <span className="text-xs font-medium flex items-center gap-1.5">
                    <ShieldAlert size={12} className="text-yellow-400" />
                    Fault Injection ({result.fault_results.length} scenarios)
                  </span>
                  {faultsOpen ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
                </button>
                {faultsOpen && (
                  <CardContent className="px-4 pb-3 space-y-2">
                    {result.fault_results.map((fr, i) => (
                      <FaultCard key={i} fault={fr} />
                    ))}
                  </CardContent>
                )}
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

            {/* Raw netlist (collapsible) */}
            {result.netlist && (
              <Card>
                <button
                  className="w-full flex items-center justify-between px-4 py-3"
                  onClick={() => setNetlistOpen(v => !v)}
                >
                  <span className="text-xs font-medium text-muted-foreground flex items-center gap-1.5">
                    <Cpu size={12} />
                    SPICE Netlist
                  </span>
                  {netlistOpen ? <ChevronDown size={13} /> : <ChevronRight size={13} />}
                </button>
                {netlistOpen && (
                  <CardContent className="px-4 pb-4">
                    <pre className="text-xs font-mono bg-muted/40 rounded-md p-3 overflow-x-auto whitespace-pre-wrap text-muted-foreground leading-relaxed">
                      {result.netlist}
                    </pre>
                  </CardContent>
                )}
              </Card>
            )}
          </div>
        )}
      </div>
    </ScrollArea>
  );
}

// ─── Sub-components ───────────────────────────────────────────────────────────

function VerdictCard({ status, result }: { status: "pass" | "warn" | "fail"; result: SimulationResult }) {
  const s = STATUS_STYLES[status];
  const label = status === "pass" ? "Circuit OK" : status === "warn" ? "Needs Attention" : "Issues Found";
  const ngDesc = result.ngspice_available ? "ngspice" : "AI estimate";
  return (
    <Card className={cn("border", s.badge)}>
      <CardContent className="px-4 py-3 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <div className={cn("w-2.5 h-2.5 rounded-full", s.dot)} />
          <span className="text-sm font-semibold">{label}</span>
        </div>
        <div className="flex items-center gap-2">
          {result.components_simulated != null && (
            <span className="text-xs text-muted-foreground">{result.components_simulated} components</span>
          )}
          <Badge variant="outline" className="text-xs">{ngDesc}</Badge>
        </div>
      </CardContent>
    </Card>
  );
}

function StressTable({ entries }: { entries: StressEntry[] }) {
  return (
    <Card>
      <CardHeader className="pb-2 pt-3 px-4">
        <CardTitle className="text-xs text-muted-foreground font-normal">Component Stress</CardTitle>
      </CardHeader>
      <CardContent className="px-4 pb-3">
        <div className="space-y-1.5">
          {entries.map((e, i) => {
            const s = STATUS_STYLES[e.status];
            return (
              <div key={i} className="flex items-center gap-2 text-xs">
                <div className={cn("w-2 h-2 rounded-full shrink-0", s.dot)} />
                <span className="font-mono font-medium w-14 shrink-0">{e.component}</span>
                <span className="text-muted-foreground w-20 shrink-0 truncate">{e.value}</span>
                <span className="text-muted-foreground flex-1 truncate">{e.detail}</span>
              </div>
            );
          })}
        </div>
      </CardContent>
    </Card>
  );
}

function BatteryCard({ estimate }: { estimate: NonNullable<SimulationResult["battery_estimate"]> }) {
  const hours = estimate.estimated_hours ?? estimate.hours;
  const days  = estimate.estimated_days;
  return (
    <Card>
      <CardHeader className="pb-1 pt-3 px-3">
        <CardTitle className="text-xs text-muted-foreground font-normal flex items-center gap-1">
          <Battery size={11} /> {estimate.battery_type} Life
        </CardTitle>
      </CardHeader>
      <CardContent className="px-3 pb-3">
        {hours != null ? (
          <>
            <p className="text-lg font-bold text-chart-4">{hours.toFixed(0)}h</p>
            {days != null && <p className="text-xs text-muted-foreground">{days.toFixed(1)} days</p>}
            {estimate.current_draw_mA != null && (
              <p className="text-xs text-muted-foreground mt-0.5">{estimate.current_draw_mA} mA draw</p>
            )}
          </>
        ) : (
          <p className="text-xs text-muted-foreground">{estimate.note ?? "—"}</p>
        )}
      </CardContent>
    </Card>
  );
}

function ReferenceDesignCard({ design }: { design: NonNullable<SimulationResult["reference_design"]> }) {
  return (
    <Card>
      <CardHeader className="pb-1 pt-3 px-3">
        <CardTitle className="text-xs text-muted-foreground font-normal flex items-center gap-1">
          <Activity size={11} /> Pattern Match
        </CardTitle>
      </CardHeader>
      <CardContent className="px-3 pb-3">
        <p className="text-sm font-semibold leading-tight">{design.name}</p>
        <p className="text-xs text-muted-foreground mt-1 leading-snug">{design.description}</p>
        <div className="mt-1.5 flex items-center gap-1.5">
          <div className="h-1.5 rounded-full bg-emerald-500/30 flex-1 overflow-hidden">
            <div className="h-full bg-emerald-400 rounded-full" style={{ width: `${design.match_score * 100}%` }} />
          </div>
          <span className="text-xs text-muted-foreground">{Math.round(design.match_score * 100)}%</span>
        </div>
      </CardContent>
    </Card>
  );
}

function FaultCard({ fault }: { fault: FaultResult }) {
  const changed = Object.entries(fault.node_voltages).map(([n, v]) => `${n}=${v.toFixed(2)}V`).join(", ");
  return (
    <div className="rounded-md bg-muted/40 border border-border/50 px-3 py-2 text-xs">
      <div className="flex items-center justify-between">
        <span className="font-medium">{fault.component} — {fault.fault_mode}</span>
        <Badge variant="outline" className={fault.sim_ok ? "text-emerald-400 border-emerald-500/30" : "text-red-400 border-red-500/30"}>
          {fault.sim_ok ? "sim ok" : "sim fail"}
        </Badge>
      </div>
      {changed && <p className="text-muted-foreground mt-1">{changed}</p>}
    </div>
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
          {icon}{label}
        </CardTitle>
      </CardHeader>
      <CardContent className="px-3 pb-3">
        <p className={`text-xl font-bold ${color}`}>{value}</p>
      </CardContent>
    </Card>
  );
}
