import { useEffect, useRef, useState } from "react";
import { Badge } from "@/components/ui/badge";

export type VisualState =
  | "IDLE"
  | "LISTENING"
  | "THINKING"
  | "SPEAKING"
  | "PAUSED"
  | "DISCONNECTED";

export type VisualMode = "avatar" | "visualizer";

interface AiVisualPanelProps {
  audioRef: React.RefObject<HTMLAudioElement | null>;
  visualState: VisualState;
  defaultMode?: VisualMode;
  compact?: boolean;
}

export function AiVisualPanel({
  audioRef,
  visualState,
  defaultMode = "avatar",
  compact = false,
}: AiVisualPanelProps) {
  const [mode, setMode] = useState<VisualMode>(defaultMode);
  const [mouthOpen, setMouthOpen] = useState(0);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const sourceConnectedRef = useRef(false);

  useEffect(() => {
    const audioEl = audioRef.current;
    if (!audioEl || sourceConnectedRef.current) return;

    const connectAudio = () => {
      if (sourceConnectedRef.current) return;
      try {
        const AudioCtx = window.AudioContext || (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
        if (!AudioCtx) return;
        const ctx = new AudioCtx();
        const analyser = ctx.createAnalyser();
        analyser.fftSize = 64;
        const src = ctx.createMediaElementSource(audioEl);
        src.connect(analyser);
        analyser.connect(ctx.destination);
        audioCtxRef.current = ctx;
        analyserRef.current = analyser;
        sourceConnectedRef.current = true;
      } catch {
        // Fallback smoothly if Web Audio API is unavailable
      }
    };

    audioEl.addEventListener("play", connectAudio, { once: true });
    return () => {
      audioEl.removeEventListener("play", connectAudio);
    };
  }, [audioRef]);

  useEffect(() => {
    let rafId = 0;
    const dataArray = new Uint8Array(32);

    const tick = () => {
      const analyser = analyserRef.current;
      let level = 0;

      if (analyser && visualState === "SPEAKING") {
        if (audioCtxRef.current?.state === "suspended") {
          audioCtxRef.current.resume().catch(() => {});
        }
        analyser.getByteFrequencyData(dataArray);
        let sum = 0;
        for (let i = 0; i < dataArray.length; i++) sum += dataArray[i];
        level = Math.min(1, sum / (dataArray.length * 140));
      }

      setMouthOpen(visualState === "SPEAKING" ? Math.max(0.15, level) : 0);

      const canvas = canvasRef.current;
      if (canvas && mode === "visualizer") {
        const ctx2d = canvas.getContext("2d");
        if (ctx2d) {
          const w = canvas.width;
          const h = canvas.height;
          ctx2d.clearRect(0, 0, w, h);
          const bars = 24;
          const barW = (w - 24) / bars;
          for (let i = 0; i < bars; i++) {
            const val =
              visualState === "SPEAKING" && analyser
                ? (dataArray[i % dataArray.length] / 255) * (h * 0.72)
                : visualState === "LISTENING"
                ? 8 + Math.abs(Math.sin(Date.now() / 220 + i)) * 16
                : 6;
            const barH = Math.max(4, val);
            ctx2d.fillStyle = visualState === "LISTENING" ? "#14B8A6" : "#6366F1";
            ctx2d.fillRect(12 + i * barW + 2, (h - barH) / 2, Math.max(3, barW - 4), barH);
          }
        }
      }

      rafId = requestAnimationFrame(tick);
    };

    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }, [mode, visualState]);

  const statusBadgeVariant =
    visualState === "SPEAKING"
      ? "indigo"
      : visualState === "LISTENING"
      ? "teal"
      : visualState === "THINKING"
      ? "warning"
      : visualState === "DISCONNECTED"
      ? "danger"
      : "neutral";

  return (
    <div className="rounded-xl border border-[#E2E8F0] bg-[#111827] p-4 text-white">
      <div className="mb-3 flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="text-xs font-semibold tracking-wide text-slate-200">
            MockSarthi AI Interviewer
          </span>
          <Badge variant={statusBadgeVariant}>{visualState}</Badge>
        </div>

        <div className="inline-flex rounded-lg border border-slate-700 bg-slate-900 p-0.5 text-xs">
          <button
            type="button"
            onClick={() => setMode("avatar")}
            className={`rounded-md px-2.5 py-1 font-medium transition-colors cursor-pointer ${
              mode === "avatar" ? "bg-[#6366F1] text-white" : "text-slate-400 hover:text-white"
            }`}
          >
            AI Avatar
          </button>
          <button
            type="button"
            onClick={() => setMode("visualizer")}
            className={`rounded-md px-2.5 py-1 font-medium transition-colors cursor-pointer ${
              mode === "visualizer" ? "bg-[#14B8A6] text-white" : "text-slate-400 hover:text-white"
            }`}
          >
            Voice Visualizer
          </button>
        </div>
      </div>

      <div
        className={`flex items-center justify-center rounded-lg bg-slate-900/90 ${
          compact ? "h-44" : "h-56"
        }`}
      >
        {mode === "avatar" ? (
          <svg
            viewBox="0 0 180 180"
            className="h-40 w-40"
            aria-label="AI Interviewer Avatar"
          >
            <circle
              cx="90"
              cy="90"
              r="74"
              fill="#1E293B"
              stroke={
                visualState === "SPEAKING"
                  ? "#6366F1"
                  : visualState === "LISTENING"
                  ? "#14B8A6"
                  : "#334155"
              }
              strokeWidth="4"
            />
            <circle cx="90" cy="82" r="42" fill="#E2E8F0" />
            <path d="M50 156 C55 128, 125 128, 130 156" fill="#6366F1" />
            <circle cx="74" cy="76" r="4.5" fill="#0F172A" />
            <circle cx="106" cy="76" r="4.5" fill="#0F172A" />
            <ellipse
              cx="90"
              cy="100"
              rx="11"
              ry={2 + mouthOpen * 8}
              fill="#0F172A"
            />
          </svg>
        ) : (
          <canvas
            ref={canvasRef}
            width={360}
            height={140}
            className="h-36 w-full max-w-sm"
            aria-label="AI Voice Visualizer"
          />
        )}
      </div>
    </div>
  );
}
