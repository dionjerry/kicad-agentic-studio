import { useEffect, useState } from "react";
import { RefreshCw, AlertCircle, Cpu } from "lucide-react";

interface PCBViewerProps {
  pcbPath: string | null;
}

export function PCBViewer({ pcbPath }: PCBViewerProps) {
  const [key, setKey] = useState(0);
  const [kicanvasReady, setKicanvasReady] = useState(false);
  const [timedOut, setTimedOut] = useState(false);

  useEffect(() => {
    let cancelled = false;

    function check() {
      if (cancelled) return;
      if (customElements.get("kicanvas-embed")) {
        setKicanvasReady(true);
      } else {
        setTimeout(check, 400);
      }
    }

    check();

    const timeout = setTimeout(() => {
      if (!cancelled) setTimedOut(true);
    }, 12000);

    return () => {
      cancelled = true;
      clearTimeout(timeout);
    };
  }, []);

  if (!pcbPath) {
    return (
      <div className="flex flex-col items-center justify-center h-full gap-2 text-muted-foreground">
        <Cpu size={32} className="opacity-30" />
        <p className="text-sm">No PCB layout open</p>
        <p className="text-xs">Ask the AI to generate a PCB layout to see it here</p>
      </div>
    );
  }

  if (timedOut && !kicanvasReady) {
    return (
      <div className="flex flex-col items-center justify-center h-full gap-3 text-muted-foreground px-6 text-center">
        <AlertCircle size={28} className="opacity-40" />
        <p className="text-sm font-medium">PCB viewer failed to load</p>
        <p className="text-xs opacity-70">kicanvas.org may be unreachable. Try refreshing the page.</p>
        <p className="text-xs font-mono opacity-50 break-all">{pcbPath}</p>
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

  const filename = pcbPath.split("/").pop() ?? "board.kicad_pcb";
  const fileUrl = `/api/files/serve/${encodeURIComponent(filename)}?path=${encodeURIComponent(pcbPath)}`;

  return (
    <div className="relative h-full bg-[#0d1117]">
      <button
        onClick={() => setKey((k) => k + 1)}
        className="absolute top-2 right-2 z-10 p-1.5 bg-zinc-800 hover:bg-zinc-700 rounded-lg text-zinc-400 transition-colors"
        title="Reload PCB"
      >
        <RefreshCw size={13} />
      </button>
      {/* @ts-expect-error kicanvas custom element */}
      <kicanvas-embed
        key={key}
        src={fileUrl}
        controls="full"
        style={{ width: "100%", height: "100%", display: "block" }}
      />
    </div>
  );
}
