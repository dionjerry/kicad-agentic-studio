import { useEffect, useState } from "react";
import { RefreshCw, AlertCircle } from "lucide-react";

interface SchematicViewerProps {
  schematicPath: string | null;
}

declare global {
  namespace JSX {
    interface IntrinsicElements {
      "kicanvas-embed": React.DetailedHTMLProps<
        React.HTMLAttributes<HTMLElement> & {
          src?: string;
          controls?: string;
        },
        HTMLElement
      >;
    }
  }
}

export function SchematicViewer({ schematicPath }: SchematicViewerProps) {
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

    // Give up after 12 seconds — CDN may be unreachable
    const timeout = setTimeout(() => {
      if (!cancelled) setTimedOut(true);
    }, 12000);

    return () => {
      cancelled = true;
      clearTimeout(timeout);
    };
  }, []);

  function reload() {
    setKey((k) => k + 1);
  }

  if (!schematicPath) {
    return (
      <div className="flex flex-col items-center justify-center h-full gap-2 text-muted-foreground">
        <AlertCircle size={32} className="opacity-30" />
        <p className="text-sm">No schematic open</p>
        <p className="text-xs">Ask the AI to create a circuit to see it here</p>
      </div>
    );
  }

  if (timedOut && !kicanvasReady) {
    return (
      <div className="flex flex-col items-center justify-center h-full gap-3 text-muted-foreground px-6 text-center">
        <AlertCircle size={28} className="opacity-40" />
        <p className="text-sm font-medium">Schematic viewer failed to load</p>
        <p className="text-xs opacity-70">
          kicanvas.org may be unreachable. Try refreshing the page.
        </p>
        <p className="text-xs font-mono opacity-50 break-all">{schematicPath}</p>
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

  // Include filename in URL path so kicanvas can detect file type by extension
  const filename = schematicPath.split("/").pop() ?? "schematic.kicad_sch";
  const fileUrl = `/api/files/serve/${encodeURIComponent(filename)}?path=${encodeURIComponent(schematicPath)}`;

  return (
    <div className="relative h-full bg-[#0d1117]">
      <button
        onClick={reload}
        className="absolute top-2 right-2 z-10 p-1.5 bg-zinc-800 hover:bg-zinc-700 rounded-lg text-zinc-400 transition-colors"
        title="Reload schematic"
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
