import { useEffect, useRef, useState, useCallback } from "react";
import { Canvas, useThree } from "@react-three/fiber";
import { OrbitControls, Grid } from "@react-three/drei";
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

// ─── Colours ─────────────────────────────────────────────────────────────────
const PCB_GREEN  = "#1e5c2e";
const PAD_GOLD   = "#c8930a";
const SILK_WHITE = "#e0e0e0";
const BOARD_T    = 1.6;

// ─── Helpers ──────────────────────────────────────────────────────────────────

function kicadToThree(kx: number, ky: number, boardW: number, boardH: number) {
  // KiCad: origin top-left, Y down → Three.js: origin center, Y up
  return { x: kx - boardW / 2, y: -(ky - boardH / 2) };
}

function componentKind(fp: string) {
  const f = fp.toLowerCase();
  if (f.includes("arduino") || f.includes("nano") || f.includes("pro_mini") || f.includes("pro mini")) return "arduino";
  if (f.includes("esp32") || f.includes("esp-32") || f.includes("esp-12") || f.includes("wroom")) return "esp32";
  if (f.includes("led"))                                    return "led";
  if (f.includes("r_axial") || f.includes("resistor"))     return "resistor";
  if (f.includes("cp_radial") || f.includes("capacitor"))  return "capacitor";
  if (f.includes("to-92") || f.includes("to92"))           return "to92";
  if (f.includes("to-220") || f.includes("to220"))         return "to220";
  if (f.includes("dip") || f.includes("soic"))             return "ic";
  if (f.includes("battery") || f.includes("keystone"))     return "battery";
  if (f.includes("sw_") || f.includes("switch") || f.includes("push")) return "switch";
  if (f.includes("crystal"))                               return "crystal";
  if (f.includes("connector") || f.includes("pinheader"))  return "connector";
  return "generic";
}

// ─── Individual component shapes ─────────────────────────────────────────────

function ComponentBody({ kind }: { kind: string }) {
  switch (kind) {
    case "resistor":
      // Horizontal axial resistor — cylinder rotated 90° around Z
      return (
        <group>
          <mesh rotation={[0, 0, Math.PI / 2]} position={[0, 0, 1.25]} castShadow>
            <cylinderGeometry args={[1.25, 1.25, 6.5, 14]} />
            <meshStandardMaterial color="#c8a96e" roughness={0.65} />
          </mesh>
          {/* Lead wires */}
          {[-4.5, 4.5].map((ox) => (
            <mesh key={ox} rotation={[0, 0, Math.PI / 2]} position={[ox, 0, 0.4]} castShadow>
              <cylinderGeometry args={[0.25, 0.25, 2.0, 8]} />
              <meshStandardMaterial color="#aaaaaa" roughness={0.3} metalness={0.8} />
            </mesh>
          ))}
          {/* Colour bands */}
          {[-1.5, -0.5, 0.5, 2.0].map((bx, i) => (
            <mesh key={i} rotation={[0, 0, Math.PI / 2]} position={[bx, 0, 1.25]} castShadow>
              <cylinderGeometry args={[1.26, 1.26, 0.6, 14]} />
              <meshStandardMaterial color={["#d4a017", "#a0522d", "#cc4400", "#c8c8c8"][i]} roughness={0.5} />
            </mesh>
          ))}
        </group>
      );

    case "led":
      return (
        <group>
          {/* Flat base */}
          <mesh position={[0, 0, 0.6]} castShadow>
            <cylinderGeometry args={[1.5, 1.5, 1.2, 16]} />
            <meshStandardMaterial color="#cc2222" roughness={0.3} metalness={0.05} />
          </mesh>
          {/* Dome */}
          <mesh position={[0, 0, 1.5]} castShadow>
            <sphereGeometry args={[1.5, 16, 10, 0, Math.PI * 2, 0, Math.PI * 0.55]} />
            <meshStandardMaterial color="#ee3333" roughness={0.15} transparent opacity={0.85} emissive="#ff2200" emissiveIntensity={0.4} />
          </mesh>
        </group>
      );

    case "capacitor":
      return (
        <mesh position={[0, 0, 2.5]} castShadow>
          <cylinderGeometry args={[2.5, 2.5, 5.0, 16]} />
          <meshStandardMaterial color="#3355aa" roughness={0.5} metalness={0.2} />
        </mesh>
      );

    case "to92":
      return (
        <group>
          <mesh position={[0, 0, 1.8]} castShadow>
            <cylinderGeometry args={[2.1, 2.1, 3.6, 3]} />
            <meshStandardMaterial color="#1a1a1a" roughness={0.6} />
          </mesh>
          {/* Flat face marker */}
          <mesh position={[0, -2.1, 1.8]} rotation={[Math.PI / 2, 0, 0]} castShadow>
            <planeGeometry args={[4.2, 3.6]} />
            <meshStandardMaterial color="#2a2a2a" roughness={0.7} />
          </mesh>
        </group>
      );

    case "to220":
      return (
        <group>
          <mesh position={[0, 0, 2.5]} castShadow>
            <boxGeometry args={[6.6, 4.5, 5.0]} />
            <meshStandardMaterial color="#1a1a1a" roughness={0.6} />
          </mesh>
          {/* Metal tab */}
          <mesh position={[0, -2.25, 4.0]} rotation={[Math.PI / 2, 0, 0]} castShadow>
            <boxGeometry args={[6.6, 3.5, 0.3]} />
            <meshStandardMaterial color="#aaaaaa" roughness={0.3} metalness={0.9} />
          </mesh>
        </group>
      );

    case "ic":
      return (
        <group>
          <mesh position={[0, 0, 2.0]} castShadow>
            <boxGeometry args={[8.0, 6.5, 4.0]} />
            <meshStandardMaterial color="#111111" roughness={0.5} />
          </mesh>
          {/* Pin-1 marker dot */}
          <mesh position={[-3.5, 2.5, 4.05]} castShadow>
            <circleGeometry args={[0.5, 12]} />
            <meshStandardMaterial color="#888888" />
          </mesh>
          {/* Label stripe */}
          <mesh position={[0, 0, 4.05]} castShadow>
            <planeGeometry args={[6.0, 1.5]} />
            <meshStandardMaterial color={SILK_WHITE} />
          </mesh>
        </group>
      );

    case "battery":
      // Coin cell (CR2032) — cylinder axis must be Z (rotate X by 90°), otherwise
      // the default Y-axis cylinder lies sideways and its curved surface clips through the PCB.
      return (
        <group>
          <mesh position={[0, 0, 1.6]} rotation={[Math.PI / 2, 0, 0]} castShadow>
            <cylinderGeometry args={[10, 10, 3.2, 32]} />
            <meshStandardMaterial color="#888888" roughness={0.4} metalness={0.6} />
          </mesh>
          {/* + terminal nub */}
          <mesh position={[0, 0, 3.3]} rotation={[Math.PI / 2, 0, 0]} castShadow>
            <cylinderGeometry args={[2.5, 2.5, 0.4, 16]} />
            <meshStandardMaterial color="#cccccc" metalness={0.9} roughness={0.2} />
          </mesh>
        </group>
      );

    case "switch":
      return (
        <group>
          <mesh position={[0, 0, 1.5]} castShadow>
            <boxGeometry args={[10, 4.5, 3.0]} />
            <meshStandardMaterial color="#2244aa" roughness={0.5} />
          </mesh>
          {/* Actuator */}
          <mesh position={[0, 0, 3.2]} castShadow>
            <boxGeometry args={[5, 4, 1.0]} />
            <meshStandardMaterial color="#446ecc" roughness={0.4} />
          </mesh>
        </group>
      );

    case "connector":
      return (
        <mesh position={[0, 0, 2.5]} castShadow>
          <boxGeometry args={[7.62, 4.0, 5.0]} />
          <meshStandardMaterial color="#ffffff" roughness={0.6} />
        </mesh>
      );

    case "crystal":
      return (
        <mesh position={[0, 0, 2.5]} castShadow>
          <boxGeometry args={[5.0, 3.0, 5.0]} />
          <meshStandardMaterial color="#c8c8c8" roughness={0.3} metalness={0.7} />
        </mesh>
      );

    case "arduino":
      // Arduino Nano: 18×45mm blue PCB with ATmega chip + USB connector
      return (
        <group>
          {/* Board body */}
          <mesh position={[0, 0, 0.8]} castShadow>
            <boxGeometry args={[18, 45, 1.6]} />
            <meshStandardMaterial color="#1a4a8a" roughness={0.5} />
          </mesh>
          {/* ATmega chip */}
          <mesh position={[0, 2, 2.7]} castShadow>
            <boxGeometry args={[7, 7, 1.5]} />
            <meshStandardMaterial color="#111111" roughness={0.4} />
          </mesh>
          {/* USB connector */}
          <mesh position={[0, -20, 2.2]} castShadow>
            <boxGeometry args={[8, 5, 3.0]} />
            <meshStandardMaterial color="#888888" metalness={0.8} roughness={0.2} />
          </mesh>
          {/* Pin rows */}
          {[-7, 7].map((ox) => (
            <mesh key={ox} position={[ox, 0, 2.7]} castShadow>
              <boxGeometry args={[2, 40, 2.5]} />
              <meshStandardMaterial color="#f5f5dc" roughness={0.6} />
            </mesh>
          ))}
        </group>
      );

    case "esp32":
      // ESP32-WROOM-32: 18×25mm module with metal shield
      return (
        <group>
          <mesh position={[0, 0, 0.8]} castShadow>
            <boxGeometry args={[18, 25, 1.6]} />
            <meshStandardMaterial color="#2a6a2a" roughness={0.5} />
          </mesh>
          {/* Metal shield */}
          <mesh position={[0, 2, 2.5]} castShadow>
            <boxGeometry args={[16, 18, 2.2]} />
            <meshStandardMaterial color="#aaaaaa" metalness={0.7} roughness={0.3} />
          </mesh>
          {/* Antenna trace area */}
          <mesh position={[0, -10, 2.2]} castShadow>
            <boxGeometry args={[6, 4, 0.5]} />
            <meshStandardMaterial color="#ccaa00" roughness={0.4} />
          </mesh>
        </group>
      );

    default:
      return (
        <mesh position={[0, 0, 1.5]} castShadow>
          <boxGeometry args={[4.0, 4.0, 3.0]} />
          <meshStandardMaterial color="#666688" roughness={0.5} />
        </mesh>
      );
  }
}

// ─── Board with all components ─────────────────────────────────────────────

function PcbScene({ data }: { data: BoardData }) {
  const { width, height } = data.board;

  return (
    <group>
      {/* PCB substrate */}
      <mesh position={[0, 0, 0]} receiveShadow castShadow>
        <boxGeometry args={[width, height, BOARD_T]} />
        <meshStandardMaterial color={PCB_GREEN} roughness={0.55} metalness={0.05} />
      </mesh>

      {/* Top copper layer tint */}
      <mesh position={[0, 0, BOARD_T / 2 + 0.01]}>
        <planeGeometry args={[width - 0.5, height - 0.5]} />
        <meshStandardMaterial color="#1e6b35" roughness={0.4} transparent opacity={0.4} />
      </mesh>

      {/* Placed components */}
      {data.components.map((comp) => {
        const { x: tx, y: ty } = kicadToThree(comp.x, comp.y, width, height);
        const kind = componentKind(comp.footprint);
        return (
          <group
            key={comp.reference}
            position={[tx, ty, BOARD_T / 2]}
            rotation={[0, 0, (-comp.angle * Math.PI) / 180]}
          >
            <ComponentBody kind={kind} />
          </group>
        );
      })}

      {/* Gold pads on board surface */}
      {data.components.flatMap((comp) =>
        comp.pads.map((pad) => {
          const { x: px, y: py } = kicadToThree(pad.x, pad.y, width, height);
          return (
            <mesh key={`${comp.reference}-${pad.number}`} position={[px, py, BOARD_T / 2 + 0.05]}>
              {pad.shape === "circle" ? (
                <cylinderGeometry args={[Math.min(pad.w, pad.h) * 0.42, Math.min(pad.w, pad.h) * 0.42, 0.12, 12]} />
              ) : (
                <boxGeometry args={[pad.w * 0.82, pad.h * 0.82, 0.12]} />
              )}
              <meshStandardMaterial color={PAD_GOLD} roughness={0.25} metalness={0.9} />
            </mesh>
          );
        })
      )}
    </group>
  );
}

// ─── Camera auto-fit ──────────────────────────────────────────────────────────

function CameraFit({ data }: { data: BoardData | null }) {
  const { camera } = useThree();
  const fitted = useRef(false);

  useEffect(() => {
    if (!data || fitted.current) return;
    const { width, height } = data.board;
    const diag = Math.sqrt(width * width + height * height);
    camera.position.set(width * 0.3, -diag * 0.6, diag * 0.75);
    camera.lookAt(0, 0, 0);
    fitted.current = true;
  }, [data, camera]);

  return null;
}

// ─── Main export ─────────────────────────────────────────────────────────────

export function ThreeDViewer({ projectPath, backendUrl, existingImagePath, pcbPath }: ThreeDViewerProps) {
  const [boardData, setBoardData] = useState<BoardData | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Default to PNG view when a kicad-cli render is available — it's higher quality
  const [showPng, setShowPng] = useState(!!existingImagePath);
  const [pngUrl, setPngUrl] = useState<string | null>(null);

  const derivedPcbPath = pcbPath ?? (() => {
    if (!projectPath) return null;
    const name = projectPath.replace(/\/$/, "").split("/").pop() ?? "";
    return `${projectPath}/${name}.kicad_pcb`;
  })();

  const loadBoard = useCallback(async (path: string) => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch(`${backendUrl}/api/pcb/board-data?path=${encodeURIComponent(path)}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = (await res.json()) as BoardData;
      setBoardData(data);
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }, [backendUrl]);

  useEffect(() => {
    if (derivedPcbPath) void loadBoard(derivedPcbPath);
  }, [derivedPcbPath, loadBoard]);

  useEffect(() => {
    if (existingImagePath) {
      const filename = existingImagePath.split("/").pop() ?? "render.png";
      setPngUrl(`/api/files/serve/${encodeURIComponent(filename)}?path=${encodeURIComponent(existingImagePath)}&t=${Date.now()}`);
      setShowPng(true);
    }
  }, [existingImagePath]);

  if (!projectPath && !pcbPath) {
    return (
      <div className="flex flex-col items-center justify-center h-full gap-2 text-muted-foreground">
        <Box size={32} className="opacity-30" />
        <p className="text-sm">No project open</p>
        <p className="text-xs">Ask the AI to generate a PCB</p>
      </div>
    );
  }

  return (
    <div className="relative h-full bg-[#0f0f1a]">
      {/* Toolbar */}
      <div className="absolute top-2 right-2 z-10 flex gap-1.5">
        {pngUrl && (
          <Button variant="outline" size="sm" className="h-7 text-xs bg-zinc-900/80 border-zinc-700"
            onClick={() => setShowPng((v) => !v)}>
            {showPng ? "3D" : "PNG"}
          </Button>
        )}
        <Button variant="outline" size="icon" className="h-7 w-7 bg-zinc-900/80 border-zinc-700"
          onClick={() => derivedPcbPath && void loadBoard(derivedPcbPath)} title="Reload">
          <RotateCcw size={12} />
        </Button>
      </div>

      {/* Controls hint */}
      {boardData && !showPng && (
        <div className="absolute bottom-3 left-1/2 -translate-x-1/2 z-10 text-[10px] text-zinc-600 pointer-events-none flex gap-4">
          <span>drag — rotate</span><span>scroll — zoom</span><span>right drag — pan</span>
        </div>
      )}

      {loading && (
        <div className="flex items-center justify-center h-full gap-3 text-muted-foreground">
          <div className="w-7 h-7 border-2 border-primary border-t-transparent rounded-full animate-spin" />
          <span className="text-sm">Loading board…</span>
        </div>
      )}

      {error && !loading && (
        <div className="flex flex-col items-center justify-center h-full gap-3 text-muted-foreground px-8 text-center">
          <AlertCircle size={28} className="opacity-40" />
          <p className="text-sm">{error}</p>
          <Button variant="outline" size="sm" onClick={() => derivedPcbPath && void loadBoard(derivedPcbPath)}>Retry</Button>
        </div>
      )}

      {!loading && !error && showPng && pngUrl && (
        <img src={pngUrl} alt="3D render" className="w-full h-full object-contain" />
      )}

      {!loading && !error && !showPng && boardData && (
        <Canvas
          shadows
          camera={{ fov: 45, near: 0.1, far: 2000, position: [0, -60, 60] }}
          gl={{ antialias: true }}
          style={{ background: "#0f0f1a" }}
        >
          <CameraFit data={boardData} />

          <ambientLight intensity={0.55} />
          <directionalLight position={[40, 60, 80]} intensity={1.3} castShadow shadow-mapSize={[2048, 2048]} />
          <directionalLight position={[-30, -20, 40]} intensity={0.35} />
          <pointLight position={[0, 0, 60]} intensity={0.2} color="#88aaff" />

          <PcbScene data={boardData} />

          <Grid
            position={[0, 0, -BOARD_T / 2 - 0.5]}
            args={[300, 300]}
            cellSize={10}
            cellThickness={0.4}
            cellColor="#1e1e3a"
            sectionSize={50}
            sectionColor="#2a2a4a"
            fadeDistance={400}
            infiniteGrid
          />

          <OrbitControls makeDefault enableDamping dampingFactor={0.07} minDistance={5} maxDistance={600} />
        </Canvas>
      )}
    </div>
  );
}
