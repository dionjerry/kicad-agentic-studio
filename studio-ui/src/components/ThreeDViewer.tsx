import { useEffect, useRef, useState, useCallback } from "react";
import { Canvas, useThree } from "@react-three/fiber";
import { OrbitControls, Grid } from "@react-three/drei";
import * as THREE from "three";
import { RotateCcw, AlertCircle, Box } from "lucide-react";
import { Button } from "@/components/ui/button";

interface Pad {
  number: string;
  type: string;
  shape: string;
  x: number;
  y: number;
  w: number;
  h: number;
}

interface Component {
  reference: string;
  value: string;
  footprint: string;
  x: number;
  y: number;
  angle: number;
  pads: Pad[];
}

interface BoardData {
  board: { width: number; height: number; thickness: number };
  components: Component[];
}

interface ThreeDViewerProps {
  projectPath: string | null;
  backendUrl: string;
  existingImagePath?: string | null;
  pcbPath?: string | null;
}

// ─── PCB 3D Scene ────────────────────────────────────────────────────────────

const PCB_GREEN = new THREE.Color("#1a6b3a");
const PAD_GOLD  = new THREE.Color("#d4a017");
const SILK_WHITE = new THREE.Color("#e8e8e8");
const BOARD_THICKNESS = 1.6;

function PcbBoard({ data }: { data: BoardData }) {
  const { width, height } = data.board;
  const cx = width / 2;
  const cy = height / 2;

  return (
    <group>
      {/* Board substrate */}
      <mesh position={[0, 0, 0]} receiveShadow castShadow>
        <boxGeometry args={[width, height, BOARD_THICKNESS]} />
        <meshStandardMaterial color={PCB_GREEN} roughness={0.6} metalness={0.1} />
      </mesh>

      {/* Components */}
      {data.components.map((comp) => (
        <ComponentMesh
          key={comp.reference}
          comp={comp}
          boardCx={cx}
          boardCy={cy}
          boardThickness={BOARD_THICKNESS}
        />
      ))}
    </group>
  );
}

function ComponentMesh({
  comp,
  boardCx,
  boardCy,
  boardThickness,
}: {
  comp: Component;
  boardCx: number;
  boardCy: number;
  boardThickness: number;
}) {
  // KiCad coords: origin top-left, Y grows down. Three.js: Y grows up.
  const tx = comp.x - boardCx;
  const ty = -(comp.y - boardCy);
  const tz = boardThickness / 2;
  const fp = comp.footprint.toLowerCase();

  // Pick component appearance by footprint type
  const isTHT = comp.pads.some((p) => p.type === "thru_hole");
  const isLED = fp.includes("led");
  const isIC = fp.includes("dip") || fp.includes("soic") || fp.includes("tqfp");
  const isRes = fp.includes("resistor") || fp.includes("r_axial");
  const isCap = fp.includes("capacitor") || fp.includes("cp_radial");
  const isTO = fp.includes("to-92") || fp.includes("to-220");

  // Body dimensions (rough approximations from footprint)
  let bw = 3.5, bh = 3.5, bd = 2.5;
  if (isRes)  { bw = 6.0; bh = 2.5; bd = 2.5; }
  if (isCap)  { bw = 5.0; bh = 5.0; bd = 5.0; }
  if (isLED)  { bw = 3.0; bh = 3.0; bd = 4.5; }
  if (isIC)   { bw = 8.0; bh = 6.5; bd = 3.5; }
  if (isTO)   { bw = 5.0; bh = 4.5; bd = 4.0; }

  const bodyColor = isLED
    ? new THREE.Color("#cc2222")
    : isIC
    ? new THREE.Color("#222222")
    : isRes
    ? new THREE.Color("#d4b483")
    : isCap
    ? new THREE.Color("#3366bb")
    : isTO
    ? new THREE.Color("#444444")
    : new THREE.Color("#888888");

  return (
    <group position={[tx, ty, tz]} rotation={[0, 0, (-comp.angle * Math.PI) / 180]}>
      {/* Component body */}
      {isRes ? (
        // Cylindrical resistor body
        <mesh position={[0, 0, bd / 2]} castShadow>
          <cylinderGeometry args={[1.25, 1.25, bw, 12]} />
          <meshStandardMaterial color={bodyColor} roughness={0.7} />
        </mesh>
      ) : isLED ? (
        // Dome LED
        <mesh position={[0, 0, bd / 2]} castShadow>
          <sphereGeometry args={[1.5, 16, 12, 0, Math.PI * 2, 0, Math.PI / 2]} />
          <meshStandardMaterial color={bodyColor} roughness={0.2} metalness={0.1} emissive={bodyColor} emissiveIntensity={0.3} />
        </mesh>
      ) : (
        <mesh position={[0, 0, bd / 2]} castShadow>
          <boxGeometry args={[bw, bh, bd]} />
          <meshStandardMaterial color={bodyColor} roughness={0.5} metalness={isIC ? 0.1 : 0.0} />
        </mesh>
      )}

      {/* THT lead holes — gold rings on board surface */}
      {isTHT && comp.pads.map((pad) => {
        const px = pad.x - (comp.x);
        const py = -(pad.y - comp.y);
        const r = Math.min(pad.w, pad.h) * 0.4;
        return (
          <mesh key={pad.number} position={[px - tx + tx, py - ty + ty - ty, -BOARD_THICKNESS / 2 - 0.01]} rotation={[Math.PI / 2, 0, 0]}>
            <torusGeometry args={[r, r * 0.35, 8, 16]} />
            <meshStandardMaterial color={PAD_GOLD} roughness={0.3} metalness={0.9} />
          </mesh>
        );
      })}

      {/* Reference label plane */}
      <mesh position={[0, bh / 2 + 0.3, bd + 0.1]}>
        <planeGeometry args={[Math.max(bw * 0.9, 2), 1]} />
        <meshStandardMaterial color={SILK_WHITE} transparent opacity={0.7} />
      </mesh>
    </group>
  );
}

// Pads on board surface (for SMD components or better THT rendering)
function BoardPads({ data }: { data: BoardData }) {
  const cx = data.board.width / 2;
  const cy = data.board.height / 2;
  const z = BOARD_THICKNESS / 2 + 0.05;

  return (
    <>
      {data.components.flatMap((comp) =>
        comp.pads
          .filter((p) => p.type === "thru_hole" || p.type === "smd")
          .map((pad) => {
            const px = pad.x - cx;
            const py = -(pad.y - cy);
            return (
              <mesh key={`${comp.reference}-${pad.number}`} position={[px, py, z]}>
                {pad.shape === "circle" ? (
                  <cylinderGeometry args={[pad.w * 0.45, pad.w * 0.45, 0.1, 12]} />
                ) : (
                  <boxGeometry args={[pad.w * 0.9, pad.h * 0.9, 0.1]} />
                )}
                <meshStandardMaterial color={PAD_GOLD} roughness={0.3} metalness={0.9} />
              </mesh>
            );
          })
      )}
    </>
  );
}

function CameraRig({ boardData }: { boardData: BoardData | null }) {
  const { camera } = useThree();
  const fitted = useRef(false);

  useEffect(() => {
    if (!boardData || fitted.current) return;
    const { width, height } = boardData.board;
    const diag = Math.sqrt(width * width + height * height);
    camera.position.set(width * 0.4, -height * 0.6, diag * 0.8);
    camera.lookAt(0, 0, 0);
    fitted.current = true;
  }, [boardData, camera]);

  return null;
}

// ─── Main Component ──────────────────────────────────────────────────────────

export function ThreeDViewer({ projectPath, backendUrl, existingImagePath, pcbPath }: ThreeDViewerProps) {
  const [boardData, setBoardData] = useState<BoardData | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [mode, setMode] = useState<"3d" | "png">("3d");
  const [pngUrl, setPngUrl] = useState<string | null>(null);

  const loadBoardData = useCallback(async (pcb: string) => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${backendUrl}/api/pcb/board-data?path=${encodeURIComponent(pcb)}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = (await res.json()) as BoardData & { success?: boolean };
      if (data.components?.length === 0) {
        setError("PCB has no placed components yet.");
      } else {
        setBoardData(data);
      }
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }, [backendUrl]);

  // Derive PCB path from project or explicit prop
  const derivedPcbPath = pcbPath ?? (() => {
    if (!projectPath) return null;
    const name = projectPath.replace(/\/$/, "").split("/").pop() ?? "";
    return `${projectPath}/${name}.kicad_pcb`;
  })();

  useEffect(() => {
    if (derivedPcbPath) void loadBoardData(derivedPcbPath);
  }, [derivedPcbPath, loadBoardData]);

  // If AI rendered a PNG, also keep it available as fallback
  useEffect(() => {
    if (existingImagePath) {
      const filename = existingImagePath.split("/").pop() ?? "render.png";
      setPngUrl(`/api/files/serve/${encodeURIComponent(filename)}?path=${encodeURIComponent(existingImagePath)}&t=${Date.now()}`);
    }
  }, [existingImagePath]);

  if (!projectPath && !pcbPath) {
    return (
      <div className="flex flex-col items-center justify-center h-full gap-2 text-muted-foreground">
        <Box size={32} className="opacity-30" />
        <p className="text-sm">No project open</p>
        <p className="text-xs">Start a conversation to generate a PCB</p>
      </div>
    );
  }

  return (
    <div className="relative h-full flex flex-col bg-[#1a1a2e]">
      {/* Toolbar */}
      <div className="absolute top-2 right-2 z-10 flex gap-1">
        {pngUrl && (
          <Button
            variant="outline"
            size="sm"
            className="h-7 text-xs bg-zinc-900/80 border-zinc-700"
            onClick={() => setMode(mode === "3d" ? "png" : "3d")}
          >
            {mode === "3d" ? "PNG" : "3D"}
          </Button>
        )}
        <Button
          variant="outline"
          size="icon"
          className="h-7 w-7 bg-zinc-900/80 border-zinc-700"
          onClick={() => derivedPcbPath && void loadBoardData(derivedPcbPath)}
          title="Reload board"
        >
          <RotateCcw size={12} />
        </Button>
      </div>

      {/* Controls hint */}
      {boardData && mode === "3d" && (
        <div className="absolute bottom-3 left-1/2 -translate-x-1/2 z-10 flex gap-3 text-[10px] text-zinc-500 pointer-events-none">
          <span>🖱 drag to rotate</span>
          <span>scroll to zoom</span>
          <span>right-drag to pan</span>
        </div>
      )}

      {loading && (
        <div className="flex flex-col items-center justify-center h-full gap-3 text-muted-foreground">
          <div className="w-8 h-8 border-2 border-primary border-t-transparent rounded-full animate-spin" />
          <span className="text-sm">Loading board…</span>
        </div>
      )}

      {error && !loading && (
        <div className="flex flex-col items-center justify-center h-full gap-3 text-muted-foreground px-8 text-center">
          <AlertCircle size={28} className="opacity-40" />
          <p className="text-sm">{error}</p>
          <Button variant="outline" size="sm" onClick={() => derivedPcbPath && void loadBoardData(derivedPcbPath)}>
            Retry
          </Button>
        </div>
      )}

      {/* PNG fallback mode */}
      {!loading && !error && mode === "png" && pngUrl && (
        <img src={pngUrl} alt="3D PCB render" className="w-full h-full object-contain" />
      )}

      {/* Interactive 3D mode */}
      {!loading && !error && mode === "3d" && boardData && (
        <Canvas
          shadows
          camera={{ fov: 45, near: 0.1, far: 2000 }}
          gl={{ antialias: true, alpha: false }}
          style={{ background: "#1a1a2e" }}
        >
          <CameraRig boardData={boardData} />

          {/* Lighting */}
          <ambientLight intensity={0.5} />
          <directionalLight
            position={[50, 80, 60]}
            intensity={1.2}
            castShadow
            shadow-mapSize={[2048, 2048]}
          />
          <directionalLight position={[-30, 40, -20]} intensity={0.4} />
          <pointLight position={[0, 0, 40]} intensity={0.3} color="#aaccff" />

          {/* PCB */}
          <PcbBoard data={boardData} />
          <BoardPads data={boardData} />

          {/* Floor grid */}
          <Grid
            position={[0, 0, -BOARD_THICKNESS / 2 - 0.1]}
            args={[200, 200]}
            cellSize={10}
            cellThickness={0.5}
            cellColor="#2a2a4a"
            sectionSize={50}
            sectionColor="#3a3a5a"
            fadeDistance={300}
            infiniteGrid
          />

          <OrbitControls
            makeDefault
            enableDamping
            dampingFactor={0.08}
            minDistance={5}
            maxDistance={500}
          />
        </Canvas>
      )}
    </div>
  );
}
