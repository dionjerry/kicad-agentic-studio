import { useEffect, useState } from "react";
import { RotateCcw, AlertCircle } from "lucide-react";

interface ThreeDViewerProps {
  projectPath: string | null;
  backendUrl: string;
}

export function ThreeDViewer({ projectPath, backendUrl }: ThreeDViewerProps) {
  const [imgUrl, setImgUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function render() {
    if (!projectPath) return;
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${backendUrl}/api/mcp/tool`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          tool: "render_pcb_3d",
          args: { project_path: projectPath },
        }),
      });
      const data = (await res.json()) as { success?: boolean; image_path?: string; error?: string };
      if (data.success && data.image_path) {
        // Serve the PNG via the files proxy
        setImgUrl(
          `/api/files/serve?path=${encodeURIComponent(data.image_path)}&t=${Date.now()}`
        );
      } else {
        setError(data.error ?? "Render failed");
      }
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (projectPath) void render();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectPath]);

  if (!projectPath) {
    return (
      <div className="flex flex-col items-center justify-center h-full gap-2 text-zinc-600">
        <AlertCircle size={32} />
        <p className="text-sm">No project open</p>
      </div>
    );
  }

  return (
    <div className="relative h-full bg-[#0d1117] flex items-center justify-center">
      <button
        onClick={() => void render()}
        className="absolute top-2 right-2 z-10 p-1.5 bg-zinc-800 hover:bg-zinc-700 rounded-lg text-zinc-400 transition-colors"
        title="Re-render 3D"
      >
        <RotateCcw size={13} />
      </button>

      {loading && (
        <div className="flex flex-col items-center gap-2 text-zinc-500">
          <div className="w-6 h-6 border-2 border-indigo-500 border-t-transparent rounded-full animate-spin" />
          <span className="text-xs">Rendering 3D…</span>
        </div>
      )}

      {error && !loading && (
        <div className="text-center text-sm text-zinc-500 px-6">
          <AlertCircle size={24} className="mx-auto mb-2 text-zinc-700" />
          <p>{error}</p>
          <button
            onClick={() => void render()}
            className="mt-3 text-xs text-indigo-400 hover:text-indigo-300 underline"
          >
            Retry
          </button>
        </div>
      )}

      {imgUrl && !loading && (
        <img
          src={imgUrl}
          alt="3D PCB render"
          className="max-w-full max-h-full object-contain"
        />
      )}
    </div>
  );
}
