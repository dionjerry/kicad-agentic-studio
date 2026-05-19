import { useCallback, useEffect, useRef, useState, Fragment } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type { Components } from "react-markdown";
import {
  Send, Square, Trash2, Bot, Brain, ChevronDown, ChevronLeft,
  CheckCircle2, Loader2, XCircle, Clock, FileCode,
  FolderOpen, Cpu, Activity, Search, Zap, Plus, MessageSquare, ArrowDown,
  ChevronRight,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Separator } from "@/components/ui/separator";
import { cn } from "@/lib/utils";
import type { ChatMessage, ToolCall } from "../types";
import type { Thread } from "../hooks/useThreads";

const SUGGESTED = [
  "Design an LED blinker with a 555 timer",
  "Create a 3.3V LDO power supply from 5V",
  "Add ESP32 with BME280 temperature sensor",
];

// ── Tool metadata ─────────────────────────────────────────────────────────────

type IconComp = React.FC<{ size?: number; className?: string }>;
const TOOL_META: Record<string, { label: string; icon: IconComp; color: string }> = {
  list_known_virtual_parts:         { label: "Checking available components",    icon: Search,    color: "text-blue-400" },
  create_schematic_project:         { label: "Creating KiCad project",           icon: FolderOpen, color: "text-violet-400" },
  add_component:                    { label: "Adding component",                  icon: Cpu,        color: "text-cyan-400" },
  add_wire:                         { label: "Drawing wire connections",          icon: FileCode,   color: "text-cyan-400" },
  add_power_symbol:                 { label: "Adding power symbol",               icon: Zap,        color: "text-yellow-400" },
  add_net_label:                    { label: "Adding net label",                  icon: FileCode,   color: "text-slate-400" },
  create_virtual_component:         { label: "Creating custom component",         icon: Cpu,        color: "text-violet-400" },
  read_schematic:                   { label: "Reading schematic file",            icon: FileCode,   color: "text-slate-400" },
  run_erc:                          { label: "Running electrical rule check",     icon: Activity,   color: "text-orange-400" },
  create_pcb:                       { label: "Generating PCB layout",             icon: Cpu,        color: "text-green-400" },
  render_pcb_3d:                    { label: "Rendering 3D view",                icon: Cpu,        color: "text-emerald-400" },
  export_pcb_step:                  { label: "Exporting STEP file",              icon: FolderOpen, color: "text-slate-400" },
  run_drc:                          { label: "Running design rule check",         icon: Activity,   color: "text-orange-400" },
  simulate_circuit:                 { label: "Running simulation",               icon: Activity,   color: "text-pink-400" },
  search_lcsc:                      { label: "Searching LCSC for parts",         icon: Search,     color: "text-blue-400" },
  get_lcsc_part_detail:             { label: "Looking up component details",     icon: Search,     color: "text-blue-400" },
  generate_bom:                     { label: "Generating bill of materials",     icon: FileCode,   color: "text-slate-400" },
  list_projects:                    { label: "Listing projects",                 icon: FolderOpen, color: "text-slate-400" },
  get_project_structure:            { label: "Reading project structure",        icon: FolderOpen, color: "text-slate-400" },
  open_project:                     { label: "Opening project",                  icon: FolderOpen, color: "text-violet-400" },
  validate_project:                 { label: "Validating project",               icon: Activity,   color: "text-orange-400" },
  generate_pcb_thumbnail:           { label: "Generating PCB thumbnail",         icon: Cpu,        color: "text-green-400" },
  generate_project_thumbnail:       { label: "Generating project thumbnail",     icon: Cpu,        color: "text-emerald-400" },
  get_drc_history_tool:             { label: "Reading DRC history",              icon: Activity,   color: "text-orange-400" },
  run_drc_check:                    { label: "Running DRC check",                icon: Activity,   color: "text-orange-400" },
  analyze_bom:                      { label: "Analyzing bill of materials",      icon: FileCode,   color: "text-slate-400" },
  export_bom_csv:                   { label: "Exporting BOM as CSV",             icon: FileCode,   color: "text-slate-400" },
  extract_schematic_netlist:        { label: "Extracting schematic netlist",     icon: FileCode,   color: "text-cyan-400" },
  extract_project_netlist:          { label: "Extracting project netlist",       icon: FileCode,   color: "text-cyan-400" },
  analyze_schematic_connections:    { label: "Analyzing schematic connections",  icon: Activity,   color: "text-blue-400" },
  find_component_connections:       { label: "Finding component connections",    icon: Search,     color: "text-blue-400" },
  identify_circuit_patterns:        { label: "Identifying circuit patterns",     icon: Zap,        color: "text-yellow-400" },
  analyze_project_circuit_patterns: { label: "Analyzing circuit patterns",      icon: Zap,        color: "text-yellow-400" },
  // Self-healing tools
  read_pcb:                          { label: "Reading PCB layout",              icon: Cpu,        color: "text-green-400" },
  validate_design:                   { label: "Validating full design",          icon: Activity,   color: "text-orange-400" },
  add_footprint_to_pcb:              { label: "Adding missing component to PCB", icon: Cpu,        color: "text-cyan-400" },
  update_footprint:                  { label: "Updating component footprint",    icon: Cpu,        color: "text-violet-400" },
  ensure_3d_render:                  { label: "Ensuring 3D render exists",       icon: Cpu,        color: "text-emerald-400" },
  get_component_pins:                { label: "Looking up component pins",       icon: Search,     color: "text-blue-400" },
} as Record<string, { label: string; icon: IconComp; color: string }>;

function toolMeta(name: string): { label: string; icon: IconComp; color: string } {
  return TOOL_META[name] ?? { label: name.replace(/_/g, " "), icon: Zap as IconComp, color: "text-muted-foreground" };
}

// ── Markdown renderer ──────────────────────────────────────────────────────────

const mdComponents: Components = {
  p:      ({ children }) => <p className="mb-2 last:mb-0 leading-relaxed">{children}</p>,
  strong: ({ children }) => <strong className="font-semibold text-foreground">{children}</strong>,
  em:     ({ children }) => <em className="italic">{children}</em>,
  ul:     ({ children }) => <ul className="mb-2 ml-3 space-y-0.5 list-disc">{children}</ul>,
  ol:     ({ children }) => <ol className="mb-2 ml-3 space-y-0.5 list-decimal">{children}</ol>,
  li:     ({ children }) => <li className="leading-relaxed">{children}</li>,
  h1:     ({ children }) => <h1 className="text-base font-bold mb-1.5 mt-2 first:mt-0">{children}</h1>,
  h2:     ({ children }) => <h2 className="text-sm font-bold mb-1 mt-2 first:mt-0">{children}</h2>,
  h3:     ({ children }) => <h3 className="text-sm font-semibold mb-1 mt-1.5 first:mt-0">{children}</h3>,
  code:   ({ children, className }) => {
    const isBlock = className?.includes("language-");
    return isBlock ? (
      <code className="block bg-black/30 rounded-md px-3 py-2 text-xs font-mono my-2 overflow-x-auto whitespace-pre">
        {children}
      </code>
    ) : (
      <code className="bg-black/30 rounded px-1 py-0.5 text-xs font-mono">{children}</code>
    );
  },
  pre:    ({ children }) => <>{children}</>,
  hr:     () => <hr className="border-border my-2" />,
  blockquote: ({ children }) => (
    <blockquote className="border-l-2 border-primary/40 pl-3 text-muted-foreground my-2 italic">
      {children}
    </blockquote>
  ),
};

// ── Sub-components ─────────────────────────────────────────────────────────────

function summariseResult(_name: string, result: Record<string, unknown>): string {
  if (typeof result.error === "string") return `Error: ${result.error}`;
  const parts: string[] = [];
  if (result.project_path)   parts.push(`Project: ${result.project_path}`);
  if (result.schematic_path) parts.push(`Schematic: ${result.schematic_path}`);
  if (result.image_path)     parts.push(`Image: ${result.image_path}`);
  if (result.pcb_path)       parts.push(`PCB: ${result.pcb_path}`);
  if (typeof result.component_count === "number") parts.push(`Components: ${result.component_count}`);
  if (typeof result.violation_count === "number")  parts.push(`Violations: ${result.violation_count}`);
  if (typeof result.error_count === "number")       parts.push(`Errors: ${result.error_count}`);
  if (typeof result.warning_count === "number")     parts.push(`Warnings: ${result.warning_count}`);
  if (result.reference)      parts.push(`Ref: ${result.reference}`);
  if (result.message)        parts.push(String(result.message));
  if (parts.length === 0 && result.success === true) return "Completed successfully";
  if (parts.length === 0) return JSON.stringify(result).slice(0, 120);
  return parts.join(" · ");
}

function ToolStep({ tc }: { tc: ToolCall }) {
  const meta = toolMeta(tc.name);
  const Icon = meta.icon;
  const [open, setOpen] = useState(false);
  const [showRaw, setShowRaw] = useState(false);
  const canExpand = tc.status === "done" || tc.status === "error";

  return (
    <div>
      <div
        className={cn("flex items-start gap-2.5 py-1", canExpand && "cursor-pointer hover:opacity-80 transition-opacity")}
        onClick={() => canExpand && setOpen((o) => !o)}
      >
        {/* Status icon */}
        <div className="mt-0.5 shrink-0">
          {tc.status === "executing" && <Loader2 size={12} className="text-primary animate-spin" />}
          {tc.status === "pending"   && <Clock size={12} className="text-muted-foreground/60" />}
          {tc.status === "done"      && <CheckCircle2 size={12} className="text-green-500" />}
          {tc.status === "error"     && <XCircle size={12} className="text-destructive" />}
        </div>

        {/* Tool icon + label */}
        <div className="flex items-center gap-1.5 min-w-0 flex-1">
          <Icon size={11} className={cn("shrink-0", meta.color)} />
          <span className={cn(
            "text-xs truncate",
            tc.status === "done"  && "text-muted-foreground",
            tc.status === "error" && "text-destructive",
            (tc.status === "pending" || tc.status === "executing") && "text-foreground font-medium"
          )}>
            {meta.label}
          </span>
          {tc.status === "executing" && (
            <span className="text-xs text-muted-foreground animate-pulse">…</span>
          )}
        </div>

        {/* Expand chevron */}
        {canExpand && (
          <ChevronRight size={11} className={cn("shrink-0 text-muted-foreground/40 transition-transform", open && "rotate-90")} />
        )}
      </div>

      {/* Expanded output */}
      {open && canExpand && (
        <div className="ml-5 mb-1.5 bg-black/20 border border-border/30 rounded-lg overflow-hidden">
          {/* Summary view */}
          {!showRaw && (
            <p className="text-[11px] text-muted-foreground px-2.5 py-2 leading-relaxed">
              {summariseResult(tc.name, tc.result)}
            </p>
          )}
          {/* Raw JSON view */}
          {showRaw && (
            <pre className="text-[10px] text-muted-foreground/80 px-2.5 py-2 overflow-x-auto whitespace-pre-wrap max-h-40 font-mono leading-relaxed">
              {JSON.stringify(tc.result, null, 2)}
            </pre>
          )}
          <button
            onClick={(e) => { e.stopPropagation(); setShowRaw((r) => !r); }}
            className="w-full text-[10px] text-muted-foreground/50 hover:text-muted-foreground border-t border-border/20 px-2.5 py-1 text-left transition-colors"
          >
            {showRaw ? "Show summary" : "Show raw JSON"}
          </button>
        </div>
      )}
    </div>
  );
}

const THINKING_WORDS = [
  "Reasoning", "Analyzing", "Processing", "Calculating", "Designing",
  "Planning", "Computing", "Reflecting", "Evaluating", "Simulating",
  "Inferring", "Exploring", "Synthesizing", "Considering", "Optimizing",
];

function useThinkingWord() {
  const [idx, setIdx] = useState(() => Math.floor(Math.random() * THINKING_WORDS.length));
  useEffect(() => {
    const t = setInterval(() => {
      setIdx((i) => (i + 1) % THINKING_WORDS.length);
    }, 1800);
    return () => clearInterval(t);
  }, []);
  return THINKING_WORDS[idx];
}

function ThinkingBlock({ thinking, isStreaming }: { thinking: string; isStreaming: boolean }) {
  const [open, setOpen] = useState(true);
  const word = useThinkingWord();

  return (
    <div className="mb-2">
      <button
        onClick={() => setOpen((o) => !o)}
        className="flex items-center gap-2 text-xs text-muted-foreground hover:text-foreground transition-colors"
      >
        {/* Ripple orb */}
        {isStreaming ? (
          <span className="relative flex items-center justify-center w-4 h-4 shrink-0">
            <span className="ripple-ring absolute inset-0 rounded-full border border-primary/50" />
            <span className="ripple-ring animation-delay-500 absolute inset-0 rounded-full border border-primary/30" />
            <Brain size={9} className="text-primary relative z-10" />
          </span>
        ) : (
          <Brain size={11} className="text-primary/50 shrink-0" />
        )}

        <span
          key={isStreaming ? word : "done"}
          className={cn(
            "transition-opacity duration-500",
            isStreaming && "animate-fade-cycle"
          )}
        >
          {isStreaming ? `${word}…` : "Thought"}
        </span>

        <ChevronDown size={11} className={cn("transition-transform duration-200", open && "rotate-180")} />
      </button>

      {open && (
        <div className="mt-1.5 text-xs text-muted-foreground bg-black/20 border border-border/40 rounded-lg px-3 py-2.5 font-mono whitespace-pre-wrap leading-relaxed max-h-56 overflow-y-auto">
          {thinking}
          {isStreaming && (
            <span className="inline-block w-0.5 h-3 bg-primary/60 ml-0.5 animate-pulse align-middle" />
          )}
        </div>
      )}
    </div>
  );
}

function WritingIndicator() {
  return (
    <span className="flex items-center gap-1.5 py-0.5">
      <span className="text-xs text-muted-foreground/70 italic">Writing</span>
      <span className="flex items-end gap-0.5 h-3">
        {[0, 1, 2].map((i) => (
          <span
            key={i}
            className="block w-1 rounded-full bg-primary/60"
            style={{
              height: "4px",
              animation: "writing-dot 1.2s ease-in-out infinite",
              animationDelay: `${i * 0.2}s`,
            }}
          />
        ))}
      </span>
    </span>
  );
}

function MessageBubble({ message, isStreaming }: { message: ChatMessage; isStreaming: boolean }) {
  const isUser   = message.role === "user";
  const hasTools = !isUser && !!message.toolCalls?.length;
  const isThinkingOnly = !isUser && !message.content && !!message.thinking;

  return (
    <div className={cn("flex gap-2.5 px-3 py-2", isUser ? "flex-row-reverse" : "flex-row")}>
      {/* Avatar */}
      <div className={cn(
        "w-7 h-7 rounded-full flex items-center justify-center shrink-0 mt-0.5 text-xs font-semibold",
        isUser ? "bg-primary text-primary-foreground" : "bg-muted text-muted-foreground"
      )}>
        {isUser ? "U" : <Bot size={13} />}
      </div>

      <div className="max-w-[88%] min-w-0 space-y-1.5">

        {/* Thinking */}
        {!isUser && message.thinking && (
          <ThinkingBlock thinking={message.thinking} isStreaming={isThinkingOnly && isStreaming} />
        )}

        {/* Tool steps card — visible as soon as first tool is called */}
        {hasTools && (
          <div className="bg-muted/20 border border-border/50 rounded-xl px-3 py-2">
            <p className="text-[10px] font-semibold uppercase tracking-wider text-muted-foreground/60 mb-1">
              Actions
            </p>
            {message.toolCalls!.map((tc) => <ToolStep key={tc.id} tc={tc} />)}
          </div>
        )}

        {/* Message bubble — only if there's text content or no tools yet */}
        {(message.content || !hasTools) && (
          <div className={cn(
            "rounded-2xl px-3.5 py-2.5 text-sm",
            isUser
              ? "bg-primary text-primary-foreground rounded-tr-sm"
              : "bg-muted text-foreground rounded-tl-sm"
          )}>
            {message.content ? (
              <>
                <ReactMarkdown remarkPlugins={[remarkGfm]} components={mdComponents}>
                  {message.content}
                </ReactMarkdown>
                {isStreaming && (
                  <span className="inline-block w-0.5 h-3.5 bg-current ml-0.5 animate-pulse align-middle" />
                )}
              </>
            ) : (
              <WritingIndicator />
            )}
          </div>
        )}
      </div>
    </div>
  );
}

// ── Directory picker ───────────────────────────────────────────────────────────

// Phrases that mean the AI is ASKING for a path (not reporting one it already used)
const DIR_REQUEST_PATTERNS = [
  /where.*(?:would you like|do you want|should i|can i).*(?:save|create|store|put)/i,
  /(?:provide|give|enter|specify|tell me).*(?:director|folder|path)/i,
  /(?:director|folder|path).*(?:you.*want|you.*like|prefer)/i,
  /could you.*(?:provide|give|share).*(?:path|director)/i,
  /what.*(?:director|folder|path).*(?:save|create|use)/i,
  /let me know.*(?:path|director|folder)/i,
];

// Phrases that mean the AI already has a path / already created something
const DIR_SUCCESS_PATTERNS = [
  /created successfully/i,
  /has been created/i,
  /project path:/i,
  /set up.*for you/i,
  /here'?s what was/i,
];

function needsDirectoryPicker(content: string): boolean {
  if (DIR_SUCCESS_PATTERNS.some((re) => re.test(content))) return false;
  return DIR_REQUEST_PATTERNS.some((re) => re.test(content));
}

const QUICK_PATHS = [
  "~/Documents/KiCad Projects",
  "~/Desktop/KiCad",
  "~/Projects/KiCad",
];

function DirectoryPickerCard({ onSelect }: { onSelect: (path: string) => void }) {
  const [path, setPath] = useState(QUICK_PATHS[0]);
  const [sent, setSent] = useState(false);

  function submit() {
    const p = path.trim();
    if (!p || sent) return;
    setSent(true);
    onSelect(p);
  }

  return (
    <div className="mx-3 mb-3 bg-muted/25 border border-border/60 rounded-xl p-3 space-y-2.5">
      <div className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground">
        <FolderOpen size={12} className="text-primary" />
        Choose project folder
      </div>

      {/* Quick-pick chips */}
      <div className="flex gap-1.5 flex-wrap">
        {QUICK_PATHS.map((p) => (
          <button
            key={p}
            onClick={() => setPath(p)}
            className={cn(
              "text-[11px] px-2 py-0.5 rounded-full border transition-colors font-mono",
              path === p
                ? "border-primary/60 bg-primary/10 text-primary"
                : "border-border/50 text-muted-foreground hover:border-border hover:text-foreground"
            )}
          >
            {p}
          </button>
        ))}
      </div>

      {/* Text input + submit */}
      <div className="flex gap-2">
        <input
          value={path}
          onChange={(e) => setPath(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && submit()}
          disabled={sent}
          className="flex-1 text-xs bg-background border border-border rounded-lg px-2.5 py-1.5 font-mono text-foreground placeholder:text-muted-foreground/50 focus:outline-none focus:ring-1 focus:ring-ring disabled:opacity-50"
          placeholder="~/path/to/projects"
        />
        <Button
          size="sm"
          className="h-7 px-3 text-xs gap-1 shrink-0"
          onClick={submit}
          disabled={!path.trim() || sent}
        >
          {sent ? "Sent ✓" : <><FolderOpen size={11} /> Use</>}
        </Button>
      </div>
    </div>
  );
}

// ── New Project Card ───────────────────────────────────────────────────────────

// Matches bare "new project" intent without circuit specifics
const NEW_PROJECT_PATTERN = /^(?:(?:i want to|let'?s|can you|please)\s+)?(?:create|make|start|build|begin|open|new)\s+(?:a\s+)?(?:new\s+)?(?:kicad\s+)?project\s*$/i;

function NewProjectCard({
  onSubmit,
  onCancel,
}: {
  onSubmit: (msg: string) => void;
  onCancel: () => void;
}) {
  const [name, setName]   = useState("");
  const [folder, setFolder] = useState(QUICK_PATHS[0]);

  function submit() {
    const n = name.trim();
    const f = folder.trim();
    if (!n || !f) return;
    onSubmit(`Create a new KiCad project named "${n}" at ${f}/${n.toLowerCase().replace(/\s+/g, "-")}`);
  }

  return (
    <div className="mx-3 mb-3 bg-muted/25 border border-border/60 rounded-xl p-3 space-y-2.5">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground">
          <FolderOpen size={12} className="text-primary" />
          New KiCad project
        </div>
        <button onClick={onCancel} className="text-[10px] text-muted-foreground/50 hover:text-muted-foreground transition-colors">
          cancel
        </button>
      </div>

      {/* Project name */}
      <div className="space-y-1">
        <label className="text-[10px] text-muted-foreground/70 uppercase tracking-wider font-medium">Name</label>
        <input
          autoFocus
          value={name}
          onChange={(e) => setName(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && submit()}
          placeholder="My Circuit"
          className="w-full text-xs bg-background border border-border rounded-lg px-2.5 py-1.5 text-foreground placeholder:text-muted-foreground/50 focus:outline-none focus:ring-1 focus:ring-ring"
        />
      </div>

      {/* Folder */}
      <div className="space-y-1">
        <label className="text-[10px] text-muted-foreground/70 uppercase tracking-wider font-medium">Save in</label>
        <div className="flex gap-1.5 flex-wrap mb-1.5">
          {QUICK_PATHS.map((p) => (
            <button
              key={p}
              onClick={() => setFolder(p)}
              className={cn(
                "text-[11px] px-2 py-0.5 rounded-full border transition-colors font-mono",
                folder === p
                  ? "border-primary/60 bg-primary/10 text-primary"
                  : "border-border/50 text-muted-foreground hover:border-border hover:text-foreground"
              )}
            >
              {p}
            </button>
          ))}
        </div>
        <input
          value={folder}
          onChange={(e) => setFolder(e.target.value)}
          onKeyDown={(e) => e.key === "Enter" && submit()}
          placeholder="~/path/to/projects"
          className="w-full text-xs bg-background border border-border rounded-lg px-2.5 py-1.5 font-mono text-foreground placeholder:text-muted-foreground/50 focus:outline-none focus:ring-1 focus:ring-ring"
        />
      </div>

      <Button
        size="sm"
        className="w-full h-7 text-xs gap-1.5"
        onClick={submit}
        disabled={!name.trim() || !folder.trim()}
      >
        <FolderOpen size={11} />
        Create project
      </Button>
    </div>
  );
}

// ── Main panel ─────────────────────────────────────────────────────────────────

type ChatMode = "invent" | "plan" | "build";

interface ChatPanelProps {
  messages: ChatMessage[];
  isStreaming: boolean;
  error: string | null;
  onSend: (msg: string) => void;
  onStop: () => void;
  onClear: () => void;
  threads: Thread[];
  activeThreadId: string;
  onNewThread: () => void;
  onSwitchThread: (id: string) => void;
  onDeleteThread: (id: string) => void;
  mode: ChatMode;
  onModeChange: (m: ChatMode) => void;
}

const MODES: { id: ChatMode; label: string; icon: string; description: string; color: string }[] = [
  { id: "invent", label: "Invent", icon: "💡", description: "Brainstorm ideas freely — no tools", color: "text-amber-400 border-amber-400/40 bg-amber-400/10" },
  { id: "plan",   label: "Plan",   icon: "📐", description: "Architect the design — no tools", color: "text-blue-400 border-blue-400/40 bg-blue-400/10" },
  { id: "build",  label: "Build",  icon: "⚡", description: "Build schematics & PCBs with tools", color: "text-emerald-400 border-emerald-400/40 bg-emerald-400/10" },
];

function formatTime(ts: number): string {
  const d = new Date(ts);
  const now = new Date();
  if (d.toDateString() === now.toDateString()) {
    return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }
  return d.toLocaleDateString([], { month: "short", day: "numeric" });
}

export function ChatPanel({
  messages, isStreaming, error, onSend, onStop, onClear,
  threads, activeThreadId, onNewThread, onSwitchThread, onDeleteThread,
  mode, onModeChange,
}: ChatPanelProps) {
  const [input, setInput] = useState("");
  const [showThreads, setShowThreads] = useState(false);
  const [showNewProject, setShowNewProject] = useState(false);
  const [showPill, setShowPill] = useState(false);
  const scrollRef   = useRef<HTMLDivElement>(null);
  const bottomRef   = useRef<HTMLDivElement>(null);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const isAtBottomRef = useRef(true);

  const scrollToBottom = useCallback((smooth = true) => {
    const el = scrollRef.current;
    if (!el) return;
    el.scrollTo({ top: el.scrollHeight, behavior: smooth ? "smooth" : "instant" });
    setShowPill(false);
  }, []);

  const handleScroll = useCallback(() => {
    const el = scrollRef.current;
    if (!el) return;
    const atBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
    isAtBottomRef.current = atBottom;
    if (atBottom) setShowPill(false);
  }, []);

  // When messages update: scroll if at bottom, show pill if scrolled up
  useEffect(() => {
    if (isAtBottomRef.current) {
      scrollToBottom(false);
    } else {
      setShowPill(true);
    }
  }, [messages, scrollToBottom]);

  // Auto-scroll to bottom when streaming finishes
  useEffect(() => {
    if (!isStreaming) {
      scrollToBottom();
      setShowPill(false);
    }
  }, [isStreaming, scrollToBottom]);

  // Close thread panel when switching
  useEffect(() => { setShowThreads(false); }, [activeThreadId]);

  function handleSend() {
    const text = input.trim();
    if (!text || isStreaming) return;
    if (NEW_PROJECT_PATTERN.test(text)) {
      setInput("");
      setShowNewProject(true);
      return;
    }
    setInput("");
    onSend(text);
    setTimeout(() => textareaRef.current?.focus(), 0);
  }

  function handleKey(e: React.KeyboardEvent) {
    if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); handleSend(); }
  }

  const lastMsgId = messages.length > 0 ? messages[messages.length - 1].id : null;
  const activeThread = threads.find((t) => t.id === activeThreadId);

  return (
    <div className="flex flex-col h-full bg-sidebar relative overflow-hidden">

      {/* ── Thread list slide-over ─────────────────────────────────────── */}
      <div
        className={cn(
          "absolute inset-0 z-20 flex flex-col bg-sidebar transition-transform duration-200",
          showThreads ? "translate-x-0" : "-translate-x-full"
        )}
      >
        {/* Thread list header */}
        <div className="flex items-center justify-between px-3 py-3 shrink-0">
          <button
            onClick={() => setShowThreads(false)}
            className="flex items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground transition-colors"
          >
            <ChevronLeft size={13} /> Back
          </button>
          <button
            onClick={onNewThread}
            className="flex items-center gap-1 text-xs text-primary hover:text-primary/80 transition-colors font-medium"
          >
            <Plus size={12} /> New chat
          </button>
        </div>
        <Separator />
        <div className="flex-1 min-h-0 overflow-y-auto" style={{ scrollbarWidth: "thin" }}>
          <div className="p-2 space-y-0.5">
            {threads.map((t) => (
              <div
                key={t.id}
                onClick={() => onSwitchThread(t.id)}
                className={cn(
                  "group flex items-start justify-between gap-2 rounded-lg px-2.5 py-2 cursor-pointer transition-colors",
                  t.id === activeThreadId
                    ? "bg-primary/10 text-foreground"
                    : "hover:bg-muted/50 text-muted-foreground hover:text-foreground"
                )}
              >
                <div className="flex items-start gap-2 min-w-0">
                  <MessageSquare size={12} className="mt-0.5 shrink-0 opacity-60" />
                  <div className="min-w-0">
                    <p className="text-xs font-medium truncate leading-snug">{t.name}</p>
                    <p className="text-[10px] opacity-50 mt-0.5">{formatTime(t.updatedAt)}</p>
                  </div>
                </div>
                {t.id !== activeThreadId && (
                  <button
                    onClick={(e) => { e.stopPropagation(); onDeleteThread(t.id); }}
                    className="shrink-0 opacity-0 group-hover:opacity-60 hover:opacity-100! transition-opacity"
                    title="Delete"
                  >
                    <Trash2 size={11} />
                  </button>
                )}
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Header */}
      <div className="flex items-center justify-between px-3 py-2.5 shrink-0">
        <button
          onClick={() => setShowThreads(true)}
          className="flex items-center gap-1.5 min-w-0 group"
          title="All chats"
        >
          <MessageSquare size={13} className="text-muted-foreground shrink-0 group-hover:text-foreground transition-colors" />
          <span className="text-sm font-semibold truncate group-hover:text-primary transition-colors">
            {activeThread?.name ?? "Chat"}
          </span>
        </button>
        <div className="flex items-center gap-0.5 shrink-0">
          <Button variant="ghost" size="icon" className="h-6 w-6 text-muted-foreground" onClick={onNewThread} title="New chat">
            <Plus size={13} />
          </Button>
          {messages.length > 0 && (
            <Button variant="ghost" size="icon" className="h-6 w-6 text-muted-foreground" onClick={onClear} title="Clear chat">
              <Trash2 size={13} />
            </Button>
          )}
        </div>
      </div>
      <Separator />

      {/* Messages */}
      <div className="flex-1 min-h-0 relative">
        <div
          ref={scrollRef}
          onScroll={handleScroll}
          className="h-full overflow-y-auto"
          style={{ scrollbarWidth: "thin" }}
        >
          {messages.length === 0 ? (
            <div className="flex flex-col items-center justify-center min-h-64 gap-4 px-4 py-8 text-center">
              <div className="w-12 h-12 rounded-2xl bg-primary/15 flex items-center justify-center">
                <Bot size={22} className="text-primary" />
              </div>
              <div>
                <p className="font-medium text-sm">KiCad Agentic Studio</p>
                <p className="text-muted-foreground text-xs mt-1">Describe the circuit you want</p>
              </div>
              <div className="w-full space-y-2 mt-1">
                {SUGGESTED.map((s) => (
                  <button
                    key={s}
                    onClick={() => onSend(s)}
                    className="w-full text-left text-xs text-muted-foreground bg-muted/50 hover:bg-muted rounded-lg px-3 py-2 transition-colors"
                  >
                    {s}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="py-2">
              {messages.map((m, idx) => {
                const isLast = idx === messages.length - 1;
                const showDirPicker =
                  !isStreaming &&
                  isLast &&
                  m.role === "assistant" &&
                  needsDirectoryPicker(m.content);
                return (
                  <Fragment key={m.id}>
                    <MessageBubble
                      message={m}
                      isStreaming={isStreaming && m.id === lastMsgId}
                    />
                    {showDirPicker && <DirectoryPickerCard onSelect={onSend} />}
                  </Fragment>
                );
              })}
              <div ref={bottomRef} />
            </div>
          )}
        </div>

        {/* New messages pill */}
        {showPill && (
          <div className="absolute bottom-3 left-0 right-0 flex justify-center pointer-events-none z-10">
            <button
              onClick={() => scrollToBottom()}
              className="pointer-events-auto flex items-center gap-1.5 bg-primary text-primary-foreground text-xs font-medium px-3 py-1.5 rounded-full shadow-lg hover:bg-primary/90 transition-all animate-in fade-in slide-in-from-bottom-2 duration-200"
            >
              <ArrowDown size={11} />
              New messages
            </button>
          </div>
        )}
      </div>

      {/* Error */}
      {error && (
        <div className="mx-3 mb-2 px-3 py-2 rounded-lg bg-destructive/10 border border-destructive/20 text-destructive text-xs">
          {error.length > 180 ? error.slice(0, 180) + "…" : error}
        </div>
      )}

      {/* Continue button — shown when last AI message signals incomplete task */}
      {!isStreaming && (() => {
        const last = messages[messages.length - 1];
        if (last?.role === "assistant" && last.content.includes("Type **continue**")) {
          return (
            <div className="px-3 pb-2">
              <button
                onClick={() => onSend("continue")}
                className="w-full text-xs font-medium text-primary bg-primary/10 hover:bg-primary/20 border border-primary/30 rounded-lg px-3 py-2 transition-colors flex items-center justify-center gap-1.5"
              >
                ▶ Continue where you left off
              </button>
            </div>
          );
        }
        return null;
      })()}

      {/* New Project Card */}
      {showNewProject && (
        <NewProjectCard
          onSubmit={(msg) => { setShowNewProject(false); onSend(msg); }}
          onCancel={() => setShowNewProject(false)}
        />
      )}

      <Separator />
      {/* Mode switcher */}
      <div className="px-3 pt-2 shrink-0">
        <div className="flex gap-1 p-0.5 bg-muted/40 rounded-lg">
          {MODES.map((m) => (
            <button
              key={m.id}
              onClick={() => onModeChange(m.id)}
              title={m.description}
              className={`flex-1 flex items-center justify-center gap-1 px-1.5 py-1 rounded-md text-[11px] font-medium transition-all ${
                mode === m.id
                  ? `${m.color} border shadow-sm`
                  : "text-muted-foreground hover:text-foreground"
              }`}
            >
              <span>{m.icon}</span>
              <span>{m.label}</span>
            </button>
          ))}
        </div>
      </div>

      {/* Input */}
      <div className="p-3 pt-2 space-y-2 shrink-0">
        <Textarea
          ref={textareaRef}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={handleKey}
          placeholder={
            mode === "invent"
              ? "What do you want to invent…"
              : mode === "plan"
              ? "Describe what you want to plan…"
              : "Describe your circuit…"
          }
          rows={2}
          className="resize-none text-sm min-h-15 max-h-30 bg-muted/50 border-border"
        />
        <div className="flex items-center justify-between">
          <span className="text-muted-foreground text-xs">⏎ send · ⇧⏎ newline</span>
          <Button
            size="sm"
            variant={isStreaming ? "destructive" : "default"}
            onClick={isStreaming ? onStop : handleSend}
            disabled={!isStreaming && !input.trim()}
            className="h-7 px-3 text-xs gap-1.5"
          >
            {isStreaming
              ? <><Square size={11} /> Stop</>
              : <><Send size={11} /> Send</>
            }
          </Button>
        </div>
      </div>
    </div>
  );
}
