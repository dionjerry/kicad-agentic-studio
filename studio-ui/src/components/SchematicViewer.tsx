import { useEffect, useState } from "react";
import { RefreshCw, AlertCircle } from "lucide-react";

interface SchematicViewerProps {
  schematicPath: string | null;
}

declare global {
  namespace JSX {
    interface IntrinsicElements {
      "kicanvas-display": React.DetailedHTMLProps<
        React.HTMLAttributes<HTMLElement> & { src?: string; controls?: string },
        HTMLElement
      >;
    }
  }
}

export function SchematicViewer({ schematicPath }: SchematicViewerProps) {
  const [key, setKey] = useState(0);
  const [kicanvasReady, setKicanvasReady] = useState(false);

  useEffect(() => {
    // Check if kicanvas custom element is registered
    const check = () => {
      if (customElements.get("kicanvas-display")) {
        setKicanvasReady(true);
      } else {
        setTimeout(check, 500);
      }
    };
    check();
  }, []);

  function reload() {
    setKey((k) => k + 1);
  }

  if (!schematicPath) {
    return (
      <div className="flex flex-col items-center justify-center h-full gap-2 text-zinc-600">
        <AlertCircle size={32} />
        <p className="text-sm">No schematic open</p>
        <p className="text-xs">Start a conversation to generate one</p>
      </div>
    );
  }

  if (!kicanvasReady) {
    return (
      <div className="flex items-center justify-center h-full text-zinc-600 text-sm">
        Loading kicanvas…
      </div>
    );
  }

  // kicanvas needs a URL — serve the file via the agent backend proxy
  const fileUrl = `/api/files/serve?path=${encodeURIComponent(schematicPath)}`;

  return (
    <div className="relative h-full bg-[#0d1117]">
      <button
        onClick={reload}
        className="absolute top-2 right-2 z-10 p-1.5 bg-zinc-800 hover:bg-zinc-700 rounded-lg text-zinc-400 transition-colors"
        title="Reload schematic"
      >
        <RefreshCw size={13} />
      </button>
      {/* kicanvas-display is a custom element loaded from CDN in index.html */}
      {/* @ts-expect-error kicanvas custom element not in TS types */}
      <kicanvas-display
        key={key}
        src={fileUrl}
        controls="full"
        style={{ width: "100%", height: "100%", display: "block" }}
      />
    </div>
  );
}
