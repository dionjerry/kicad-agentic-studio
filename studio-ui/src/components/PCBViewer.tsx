import { useEffect, useRef, useState } from "react";
import { RefreshCw, AlertCircle, Cpu, Image, FolderOpen } from "lucide-react";
import { Button } from "@/components/ui/button";

interface PCBViewerProps {
  pcbPath: string | null;
  backendUrl?: string;
}

export function PCBViewer({ pcbPath, backendUrl = "http://localhost:3000" }: PCBViewerProps) {
  const [reloadKey, setReloadKey] = useState(0);
  const [kicanvasReady, setKicanvasReady] = useState(false);
  const [timedOut, setTimedOut] = useState(false);
  const [showFallback, setShowFallback] = useState(false);
  const [pngUrl, setPngUrl] = useState<string | null>(null);
  const [pngLoading, setPngLoading] = useState(false);
  const [manualPath, setManualPath] = useState<string | null>(null);
  const [showPathInput, setShowPathInput] = useState(false);
  const [inputValue, setInputValue] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);

  const activePcbPath = manualPath ?? pcbPath;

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
      setPngUrl(null);
      setShowFallback(false);
      setReloadKey((k) => k + 1);
    }
    setShowPathInput(false);
  }

  function openPathInput() {
    setInputValue(activePcbPath ?? "");
    setShowPathInput(true);
  }

  // Export a 2D PNG via kicad-cli when user requests fallback view
  async function loadPngFallback() {
    if (!activePcbPath) return;
    setPngLoading(true);
    try {
      const res = await fetch(`${backendUrl}/api/pcb/render-2d`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pcb_path: activePcbPath }),
      });
      if (res.ok) {
        const data = await res.json() as { output_path?: string };
        if (data.output_path) {
          const fname = data.output_path.split("/").pop() ?? "render.png";
          setPngUrl(`/api/files/serve/${encodeURIComponent(fname)}?path=${encodeURIComponent(data.output_path)}&t=${Date.now()}`);
          setShowFallback(true);
        }
      }
    } catch { /* silently ignore */ }
    setPngLoading(false);
  }

  if (!activePcbPath) {
    return (
      <div className="flex flex-col items-center justify-center h-full gap-3 text-muted-foreground px-6">
        <Cpu size={32} className="opacity-30" />
        <p className="text-sm">No PCB layout open</p>
        <p className="text-xs text-center">Ask the AI to generate a PCB layout, or enter a file path below</p>
        <div className="flex gap-2 w-full max-w-sm mt-1">
          <input
            className="flex-1 h-7 rounded-md border border-border bg-background px-2 text-xs font-mono placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-primary"
            placeholder="/path/to/file.kicad_pcb"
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
        <p className="text-sm font-medium">PCB viewer failed to load</p>
        <p className="text-xs opacity-70">kicanvas.org may be unreachable.</p>
        <Button variant="outline" size="sm" onClick={loadPngFallback} disabled={pngLoading}>
          {pngLoading ? "Rendering…" : "Show 2D render instead"}
        </Button>
      </div>
    );
  }

  if (!kicanvasReady) {
    return (
      <div className="flex flex-col items-center justify-center h-full gap-3 text-muted-foreground">
        <div className="w-6 h-6 border-2 border-primary border-t-transparent rounded-full animate-spin" />
        <p className="text-sm">Loading PCB viewer…</p>
      </div>
    );
  }

  const filename = activePcbPath.split("/").pop() ?? "board.kicad_pcb";
  const embedKey = `${reloadKey}-${activePcbPath}`;
  const fileUrl = `/api/files/serve/${encodeURIComponent(filename)}?path=${encodeURIComponent(activePcbPath)}`;

  return (
    <div className="relative h-full bg-[#0d1117]">
      {/* Toolbar */}
      <div className="absolute top-2 right-2 z-10 flex gap-1.5 items-center">
        {showPathInput ? (
          <div className="flex gap-1.5">
            <input
              ref={inputRef}
              className="h-7 w-64 rounded-md border border-zinc-600 bg-zinc-900 px-2 text-xs font-mono text-zinc-200 placeholder:text-zinc-500 focus:outline-none focus:ring-1 focus:ring-primary"
              placeholder="/path/to/file.kicad_pcb"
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
            {pngUrl && (
              <Button variant="outline" size="sm" className="h-7 text-xs bg-zinc-900/80 border-zinc-700"
                onClick={() => setShowFallback((v) => !v)}>
                {showFallback ? "Interactive" : "PNG"}
              </Button>
            )}
            <button
              onClick={openPathInput}
              className="p-1.5 bg-zinc-800 hover:bg-zinc-700 rounded-lg text-zinc-400 transition-colors"
              title="Open file by path"
            >
              <FolderOpen size={13} />
            </button>
            <button
              onClick={() => { setShowFallback(false); setReloadKey((k) => k + 1); }}
              className="p-1.5 bg-zinc-800 hover:bg-zinc-700 rounded-lg text-zinc-400 transition-colors"
              title="Reload PCB"
            >
              <RefreshCw size={13} />
            </button>
            <button
              onClick={loadPngFallback}
              className="p-1.5 bg-zinc-800 hover:bg-zinc-700 rounded-lg text-zinc-400 transition-colors"
              title="Export 2D PNG"
              disabled={pngLoading}
            >
              <Image size={13} />
            </button>
          </>
        )}
      </div>

      {showFallback && pngUrl ? (
        <img src={pngUrl} alt="PCB 2D render" className="w-full h-full object-contain" />
      ) : (
        /* @ts-expect-error kicanvas custom element */
        <kicanvas-embed
          key={embedKey}
          src={fileUrl}
          controls="full"
          style={{ width: "100%", height: "100%", display: "block" }}
        />
      )}
    </div>
  );
}
