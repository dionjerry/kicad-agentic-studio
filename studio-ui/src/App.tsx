import { useState } from "react";
import { Settings, FolderOpen, Cpu, CircuitBoard, Box, Activity } from "lucide-react";
import clsx from "clsx";
import { ChatPanel } from "./components/ChatPanel";
import { SchematicViewer } from "./components/SchematicViewer";
import { ThreeDViewer } from "./components/ThreeDViewer";
import { SimulationPanel } from "./components/SimulationPanel";
import { SettingsModal } from "./components/SettingsModal";
import { useChat } from "./hooks/useChat";
import { useSettings } from "./hooks/useSettings";
import type { PanelId, Project } from "./types";

const PANELS: { id: PanelId; label: string; icon: React.ReactNode }[] = [
  { id: "schematic", label: "Schematic", icon: <CircuitBoard size={14} /> },
  { id: "pcb", label: "PCB", icon: <Cpu size={14} /> },
  { id: "3d", label: "3D", icon: <Box size={14} /> },
  { id: "simulation", label: "Simulation", icon: <Activity size={14} /> },
];

export default function App() {
  const { settings, saveSettings } = useSettings();
  const [showSettings, setShowSettings] = useState(false);
  const [activePanel, setActivePanel] = useState<PanelId>("schematic");
  const [project, setProject] = useState<Project | null>(null);

  const { messages, isStreaming, error, sendMessage, stop, clear } = useChat({
    backendUrl: settings.agentBackendUrl,
    projectPath: project?.path,
  });

  // Extract project info from tool call results in messages
  const latestSchematic = (() => {
    for (let i = messages.length - 1; i >= 0; i--) {
      const msg = messages[i];
      if (!msg.toolCalls) continue;
      for (const tc of msg.toolCalls) {
        const r = tc.result as Record<string, unknown>;
        if (r.schematic_path && typeof r.schematic_path === "string") {
          return r.schematic_path;
        }
      }
    }
    return project?.schematicPath ?? null;
  })();

  const latestProjectPath = (() => {
    for (let i = messages.length - 1; i >= 0; i--) {
      const msg = messages[i];
      if (!msg.toolCalls) continue;
      for (const tc of msg.toolCalls) {
        const r = tc.result as Record<string, unknown>;
        if (r.project_path && typeof r.project_path === "string") {
          return r.project_path;
        }
      }
    }
    return project?.path ?? null;
  })();

  return (
    <div className="flex flex-col h-screen bg-[#0f1117] text-zinc-100">
      {/* Top bar */}
      <header className="flex items-center justify-between px-4 py-2.5 border-b border-zinc-800 bg-[#0f1117] shrink-0">
        <div className="flex items-center gap-2.5">
          <div className="w-6 h-6 rounded-lg bg-indigo-600 flex items-center justify-center">
            <CircuitBoard size={13} className="text-white" />
          </div>
          <span className="text-sm font-semibold text-zinc-200">KiCad Agentic Studio</span>
          {project && (
            <span className="text-xs text-zinc-600 font-mono">{project.name}</span>
          )}
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => {
              const path = window.prompt("Enter project directory path:");
              if (path) setProject({ name: path.split("/").pop() ?? path, path });
            }}
            className="flex items-center gap-1.5 px-3 py-1.5 text-xs text-zinc-400 hover:text-zinc-200 hover:bg-zinc-800 rounded-lg transition-colors"
          >
            <FolderOpen size={13} />
            Open
          </button>
          <button
            onClick={() => setShowSettings(true)}
            className="p-1.5 text-zinc-500 hover:text-zinc-300 hover:bg-zinc-800 rounded-lg transition-colors"
          >
            <Settings size={15} />
          </button>
        </div>
      </header>

      {/* Main layout */}
      <div className="flex flex-1 overflow-hidden">
        {/* Chat sidebar */}
        <div className="w-80 shrink-0 border-r border-zinc-800 flex flex-col overflow-hidden">
          <ChatPanel
            messages={messages}
            isStreaming={isStreaming}
            error={error}
            onSend={sendMessage}
            onStop={stop}
            onClear={clear}
          />
        </div>

        {/* Right panel area */}
        <div className="flex-1 flex flex-col overflow-hidden">
          {/* Panel tabs */}
          <div className="flex items-center gap-1 px-3 py-2 border-b border-zinc-800 bg-[#0f1117] shrink-0">
            {PANELS.map((p) => (
              <button
                key={p.id}
                onClick={() => setActivePanel(p.id)}
                className={clsx(
                  "flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs transition-colors",
                  activePanel === p.id
                    ? "bg-zinc-800 text-zinc-100"
                    : "text-zinc-500 hover:text-zinc-300 hover:bg-zinc-800/50"
                )}
              >
                {p.icon}
                {p.label}
              </button>
            ))}
          </div>

          {/* Panel content */}
          <div className="flex-1 overflow-hidden">
            {activePanel === "schematic" && (
              <SchematicViewer schematicPath={latestSchematic} />
            )}
            {activePanel === "pcb" && (
              <div className="flex items-center justify-center h-full text-zinc-600 text-sm">
                PCB viewer — coming in Phase 4b
              </div>
            )}
            {activePanel === "3d" && (
              <ThreeDViewer
                projectPath={latestProjectPath}
                backendUrl={settings.agentBackendUrl}
              />
            )}
            {activePanel === "simulation" && (
              <SimulationPanel
                schematicPath={latestSchematic}
                backendUrl={settings.agentBackendUrl}
              />
            )}
          </div>
        </div>
      </div>

      {showSettings && (
        <SettingsModal
          settings={settings}
          onSave={saveSettings}
          onClose={() => setShowSettings(false)}
        />
      )}
    </div>
  );
}
