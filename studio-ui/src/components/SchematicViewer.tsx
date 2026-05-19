import { useEffect, useRef, useState } from "react";
import { RefreshCw, AlertCircle, FolderOpen } from "lucide-react";

interface SchematicViewerProps {
  schematicPath: string | null;
}

export function SchematicViewer({ schematicPath }: SchematicViewerProps) {
  const [reloadKey, setReloadKey] = useState(0);
  const [kicanvasReady, setKicanvasReady] = useState(false);
  const [timedOut, setTimedOut] = useState(false);
  const [manualPath, setManualPath] = useState<string | null>(null);
  const [showPathInput, setShowPathInput] = useState(false);
  const [inputValue, setInputValue] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);

  const activePath = manualPath ?? schematicPath;

  useEffect(() => {
    let cancelled = false;
    function check() {
      if (cancelled) return;
      if (customElements.get("kicanvas-embed")) setKicanvasReady(true);
      else setTimeout(check, 400);
    }
    check();
    const timeout = setTimeout(() => { if (!cancelled) setTimedOut(true); }, 5000);
    return () => { cancelled = true; clearTimeout(timeout); };
  }, []);

  useEffect(() => {
    if (showPathInput) inputRef.current?.focus();
  }, [showPathInput]);

  function applyManualPath() {
    const trimmed = inputValue.trim();
    if (trimmed) {
      setManualPath(trimmed);
      setReloadKey((k) => k + 1);
    }
    setShowPathInput(false);
  }

  function openPathInput() {
    setInputValue(activePath ?? "");
    setShowPathInput(true);
  }

  if (!activePath) {
    return (
      <div className="flex flex-col items-center justify-center h-full gap-3 text-muted-foreground px-6">
        <AlertCircle size={32} className="opacity-30" />
        <p className="text-sm">No schematic open</p>
        <p className="text-xs text-center">Ask the AI to create a circuit, or enter a file path below</p>
        <div className="flex gap-2 w-full max-w-sm mt-1">
          <input
            className="flex-1 h-7 rounded-md border border-border bg-background px-2 text-xs font-mono placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-primary"
            placeholder="/path/to/file.kicad_sch"
            value={inputValue}
            onChange={(e) => setInputValue(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter") applyManualPath(); }}
          />
          <button
            onClick={applyManualPath}
            className="h-7 px-2.5 rounded-md bg-primary text-primary-foreground text-xs hover:bg-primary/90 transition-colors"
          >
            Open
          </button>
        </div>
      </div>
    );
  }

  if (timedOut && !kicanvasReady) {
    return (
      <div className="flex flex-col items-center justify-center h-full gap-3 text-muted-foreground px-6 text-center">
        <AlertCircle size={28} className="opacity-40" />
        <p className="text-sm font-medium">Schematic viewer failed to load</p>
        <p className="text-xs opacity-70">kicanvas.org may be unreachable.</p>
      </div>
    );
  }

  if (!kicanvasReady) {
    return (
      <div className="flex flex-col items-center justify-center h-full gap-3 text-muted-foreground">
        <div className="w-6 h-6 border-2 border-primary border-t-transparent rounded-full animate-spin" />
        <p className="text-sm">Loading schematic viewer…</p>
      </div>
    );
  }

  const filename = activePath.split("/").pop() ?? "schematic.kicad_sch";
  const embedKey = `${reloadKey}-${activePath}`;
  const fileUrl = `/api/files/serve/${encodeURIComponent(filename)}?path=${encodeURIComponent(activePath)}`;

  return (
    <div className="relative h-full bg-[#0d1117]">
      <div className="absolute top-2 right-2 z-10 flex gap-1.5">
        {showPathInput ? (
          <div className="flex gap-1.5">
            <input
              ref={inputRef}
              className="h-7 w-64 rounded-md border border-zinc-600 bg-zinc-900 px-2 text-xs font-mono text-zinc-200 placeholder:text-zinc-500 focus:outline-none focus:ring-1 focus:ring-primary"
              placeholder="/path/to/file.kicad_sch"
              value={inputValue}
              onChange={(e) => setInputValue(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") applyManualPath();
                if (e.key === "Escape") setShowPathInput(false);
              }}
            />
            <button
              onClick={applyManualPath}
              className="h-7 px-2.5 rounded-md bg-primary text-primary-foreground text-xs hover:bg-primary/90 transition-colors"
            >
              Open
            </button>
          </div>
        ) : (
          <>
            <button
              onClick={openPathInput}
              className="p-1.5 bg-zinc-800 hover:bg-zinc-700 rounded-lg text-zinc-400 transition-colors"
              title="Open file by path"
            >
              <FolderOpen size={13} />
            </button>
            <button
              onClick={() => { setReloadKey((k) => k + 1); }}
              className="p-1.5 bg-zinc-800 hover:bg-zinc-700 rounded-lg text-zinc-400 transition-colors"
              title="Reload schematic"
            >
              <RefreshCw size={13} />
            </button>
          </>
        )}
      </div>

      {/* @ts-expect-error kicanvas custom element */}
      <kicanvas-embed
        key={embedKey}
        src={fileUrl}
        controls="full"
        style={{ width: "100%", height: "100%", display: "block" }}
      />
    </div>
  );
}
