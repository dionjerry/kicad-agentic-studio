import { useCallback, useEffect, useRef, useState } from "react";
import { Settings, FolderOpen, CircuitBoard, Cpu, Box, Activity } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { TooltipProvider } from "@/components/ui/tooltip";
import { ChatPanel } from "./components/ChatPanel";
import { SchematicViewer } from "./components/SchematicViewer";
import { PCBViewer } from "./components/PCBViewer";
import { ThreeDViewer } from "./components/ThreeDViewer";
import { SimulationPanel } from "./components/SimulationPanel";
import { SettingsModal } from "./components/SettingsModal";
import { useChat } from "./hooks/useChat";
import { useSettings } from "./hooks/useSettings";
import { useThreads } from "./hooks/useThreads";
import type { Project } from "./types";

const MIN_SIDEBAR = 220;
const MAX_SIDEBAR = 560;
const DEFAULT_SIDEBAR = 288;

export default function App() {
  const { settings, saveSettings } = useSettings();
  const [showSettings, setShowSettings] = useState(false);
  const [project, setProject] = useState<Project | null>(null);
  const [sidebarWidth, setSidebarWidth] = useState(DEFAULT_SIDEBAR);
  const dragging = useRef(false);

  const { threads, activeId, switchThread, createThread, deleteThread, renameThread, touchThread } = useThreads();
  const [chatMode, setChatMode] = useState<"invent" | "plan" | "build">("build");

  const { messages, isStreaming, error, sendMessage, stop, clear } = useChat({
    backendUrl: settings.agentBackendUrl,
    projectPath: project?.path,
    provider: settings.apiProvider,
    apiKey: settings.apiKey,
    model: settings.model,
    threadId: activeId,
    mode: chatMode,
    onRenameThread: (name) => renameThread(activeId, name),
    onTouchThread: () => touchThread(activeId),
  });

  // Drag-to-resize sidebar
  const onDragMouseDown = useCallback((e: React.MouseEvent) => {
    e.preventDefault();
    dragging.current = true;
  }, []);

  useEffect(() => {
    function onMouseMove(e: MouseEvent) {
      if (!dragging.current) return;
      setSidebarWidth(Math.max(MIN_SIDEBAR, Math.min(MAX_SIDEBAR, e.clientX)));
    }
    function onMouseUp() {
      dragging.current = false;
    }
    window.addEventListener("mousemove", onMouseMove);
    window.addEventListener("mouseup", onMouseUp);
    return () => {
      window.removeEventListener("mousemove", onMouseMove);
      window.removeEventListener("mouseup", onMouseUp);
    };
  }, []);

  const [activeTab, setActiveTab] = useState("schematic");

  // Persisted paths survive thread switches and page reloads
  const [persistedSchematic, setPersistedSchematic] = useState<string | null>(
    () => localStorage.getItem("kicad-studio:schematic-path")
  );
  const [persistedPcb, setPersistedPcb] = useState<string | null>(
    () => localStorage.getItem("kicad-studio:pcb-path")
  );

  // Extract latest schematic/project paths from current thread's tool call results
  const threadSchematic = (() => {
    for (let i = messages.length - 1; i >= 0; i--) {
      for (const tc of messages[i].toolCalls ?? []) {
        const r = tc.result as Record<string, unknown>;
        if (typeof r.schematic_path === "string") return r.schematic_path;
      }
    }
    return project?.schematicPath ?? null;
  })();

  const latestProjectPath = (() => {
    for (let i = messages.length - 1; i >= 0; i--) {
      for (const tc of messages[i].toolCalls ?? []) {
        const r = tc.result as Record<string, unknown>;
        if (typeof r.project_path === "string") return r.project_path;
      }
    }
    return project?.path ?? null;
  })();

  // Extract latest PCB path from tool results
  const threadPcbPath = (() => {
    for (let i = messages.length - 1; i >= 0; i--) {
      for (const tc of messages[i].toolCalls ?? []) {
        const r = tc.result as Record<string, unknown>;
        if (typeof r.pcb_path === "string") return r.pcb_path;
      }
    }
    return null;
  })();

  // Extract latest 3D render image path from tool results (tool returns "output_path")
  const latest3DImagePath = (() => {
    for (let i = messages.length - 1; i >= 0; i--) {
      for (const tc of messages[i].toolCalls ?? []) {
        if ((tc.name === "render_pcb_3d" || tc.name === "ensure_3d_render") && tc.status === "done") {
          const r = tc.result as Record<string, unknown>;
          if (typeof r.output_path === "string") return r.output_path;
        }
      }
    }
    return null;
  })();

  // Thread-found paths take priority; fall back to persisted so viewers stay
  // populated when the user switches threads or opens the app fresh.
  const latestSchematic = threadSchematic ?? persistedSchematic;
  const latestPcbPath   = threadPcbPath   ?? persistedPcb;

  // Persist whenever the current thread reveals a new path
  useEffect(() => {
    if (threadSchematic) {
      localStorage.setItem("kicad-studio:schematic-path", threadSchematic);
      setPersistedSchematic(threadSchematic);
    }
  }, [threadSchematic]);

  useEffect(() => {
    if (threadPcbPath) {
      localStorage.setItem("kicad-studio:pcb-path", threadPcbPath);
      setPersistedPcb(threadPcbPath);
    }
  }, [threadPcbPath]);

  // Auto-switch tab and update project context when AI creates files
  useEffect(() => {
    if (threadSchematic) setActiveTab("schematic");
  }, [threadSchematic]);

  useEffect(() => {
    if (threadPcbPath) setActiveTab("pcb");
  }, [threadPcbPath]);

  useEffect(() => {
    if (latest3DImagePath) setActiveTab("3d");
  }, [latest3DImagePath]);

  useEffect(() => {
    if (latestProjectPath && (!project || project.path !== latestProjectPath)) {
      setProject({
        name: latestProjectPath.split("/").pop() ?? latestProjectPath,
        path: latestProjectPath,
      });
    }
  }, [latestProjectPath]);

  function openProject() {
    const path = window.prompt("Enter project directory path:");
    if (path) setProject({ name: path.split("/").pop() ?? path, path });
  }

  return (
    <TooltipProvider>
      <div className="flex flex-col h-screen bg-background text-foreground">
        {/* Top bar */}
        <header className="flex items-center justify-between px-4 h-12 border-b border-border shrink-0">
          <div className="flex items-center gap-2.5">
            <div className="w-6 h-6 rounded-md bg-primary flex items-center justify-center">
              <CircuitBoard size={13} className="text-primary-foreground" />
            </div>
            <span className="text-sm font-semibold">KiCad Agentic Studio</span>
            {project && (
              <span className="text-xs text-muted-foreground font-mono ml-1">
                / {project.name}
              </span>
            )}
          </div>
          <div className="flex items-center gap-1">
            <Button
              variant="ghost"
              size="sm"
              className="gap-1.5 h-8 text-xs"
              onClick={openProject}
            >
              <FolderOpen size={13} />
              Open
            </Button>
            <Button
              variant="ghost"
              size="icon"
              className="h-8 w-8"
              onClick={() => setShowSettings(true)}
            >
              <Settings size={15} />
            </Button>
          </div>
        </header>

        {/* Main layout */}
        <div className="flex flex-1 overflow-hidden">
          {/* Chat sidebar */}
          <div
            className="shrink-0 border-r border-border flex flex-col overflow-hidden"
            style={{ width: sidebarWidth }}
          >
            <ChatPanel
              messages={messages}
              isStreaming={isStreaming}
              error={error}
              onSend={sendMessage}
              onStop={stop}
              onClear={clear}
              threads={threads}
              activeThreadId={activeId}
              onNewThread={createThread}
              onSwitchThread={switchThread}
              onDeleteThread={deleteThread}
              mode={chatMode}
              onModeChange={setChatMode}
            />
          </div>

          {/* Drag handle */}
          <div
            onMouseDown={onDragMouseDown}
            className="w-1 shrink-0 cursor-col-resize hover:bg-primary/40 active:bg-primary/60 transition-colors"
            title="Drag to resize"
          />

          {/* Right panel — tabbed viewers */}
          <div className="flex-1 flex flex-col overflow-hidden">
            <Tabs value={activeTab} onValueChange={setActiveTab} className="flex flex-col h-full">
              <div className="border-b border-border px-3 shrink-0">
                <TabsList className="h-11 bg-transparent gap-1 p-0">
                  {[
                    { value: "schematic", label: "Schematic", icon: CircuitBoard },
                    { value: "pcb", label: "PCB", icon: Cpu },
                    { value: "3d", label: "3D", icon: Box },
                    { value: "simulation", label: "Simulation", icon: Activity },
                  ].map(({ value, label, icon: Icon }) => (
                    <TabsTrigger
                      key={value}
                      value={value}
                      className="h-9 px-3 text-xs gap-1.5 data-[state=active]:bg-muted rounded-md"
                    >
                      <Icon size={13} />
                      {label}
                    </TabsTrigger>
                  ))}
                </TabsList>
              </div>

              <TabsContent value="schematic" className="flex-1 m-0 overflow-hidden">
                <SchematicViewer schematicPath={latestSchematic} />
              </TabsContent>
              <TabsContent value="pcb" className="flex-1 m-0 overflow-hidden">
                <PCBViewer pcbPath={latestPcbPath} backendUrl={settings.agentBackendUrl} />
              </TabsContent>
              <TabsContent value="3d" className="flex-1 m-0 overflow-hidden">
                <ThreeDViewer
                  projectPath={latestProjectPath}
                  pcbPath={latestPcbPath}
                  existingImagePath={latest3DImagePath}
                  backendUrl={settings.agentBackendUrl}
                />
              </TabsContent>
              <TabsContent value="simulation" className="flex-1 m-0 overflow-hidden">
                <SimulationPanel
                  schematicPath={latestSchematic}
                  backendUrl={settings.agentBackendUrl}
                />
              </TabsContent>
            </Tabs>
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
    </TooltipProvider>
  );
}
