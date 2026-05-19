import { useEffect, useState } from "react";
import { RotateCcw, AlertCircle, Box } from "lucide-react";
import { Button } from "@/components/ui/button";

interface ThreeDViewerProps {
  projectPath: string | null;
  backendUrl: string;
  existingImagePath?: string | null;
}

export function ThreeDViewer({ projectPath, backendUrl, existingImagePath }: ThreeDViewerProps) {
  const [imgUrl, setImgUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Show image the AI already rendered — no need to re-render
  useEffect(() => {
    if (existingImagePath) {
      const filename = existingImagePath.split("/").pop() ?? "render.png";
      setImgUrl(`/api/files/serve/${encodeURIComponent(filename)}?path=${encodeURIComponent(existingImagePath)}&t=${Date.now()}`);
      setError(null);
    }
  }, [existingImagePath]);

  async function render() {
    if (!projectPath) return;
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${backendUrl}/api/mcp/tool`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ tool: "render_pcb_3d", args: { project_path: projectPath } }),
      });
      const data = (await res.json()) as { success?: boolean; output_path?: string; error?: string };
      if (data.success && data.output_path) {
        const filename = data.output_path.split("/").pop() ?? "render.png";
        setImgUrl(`/api/files/serve/${encodeURIComponent(filename)}?path=${encodeURIComponent(data.output_path)}&t=${Date.now()}`);
      } else {
        setError(data.error ?? "Render failed");
      }
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }

  // Only auto-render via button click now — AI's render_pcb_3d tool handles the initial render
  useEffect(() => {
    if (projectPath && !existingImagePath) void render();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectPath]);

  if (!projectPath) {
    return (
      <div className="flex flex-col items-center justify-center h-full gap-2 text-muted-foreground">
        <Box size={32} className="opacity-30" />
        <p className="text-sm">No project open</p>
        <p className="text-xs">Start a conversation to generate a PCB</p>
      </div>
    );
  }

  return (
    <div className="relative h-full flex items-center justify-center bg-background">
      <Button
        variant="outline"
        size="icon"
        className="absolute top-3 right-3 z-10 h-8 w-8"
        onClick={() => void render()}
        title="Re-render 3D"
      >
        <RotateCcw size={13} />
      </Button>

      {loading && (
        <div className="flex flex-col items-center gap-3 text-muted-foreground">
          <div className="w-8 h-8 border-2 border-primary border-t-transparent rounded-full animate-spin" />
          <span className="text-sm">Rendering 3D board…</span>
        </div>
      )}

      {error && !loading && (
        <div className="flex flex-col items-center gap-3 text-muted-foreground px-8 text-center">
          <AlertCircle size={28} className="opacity-40" />
          <p className="text-sm">{error}</p>
          <Button variant="outline" size="sm" onClick={() => void render()}>Retry</Button>
        </div>
      )}

      {imgUrl && !loading && (
        <img
          src={imgUrl}
          alt="3D PCB render"
          className="max-w-full max-h-full object-contain rounded-lg"
        />
      )}
    </div>
  );
}
