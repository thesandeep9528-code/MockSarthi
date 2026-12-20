import { useEffect, useRef, useState } from "react";
import { Loader2, Mic, Pause, Play, Send, Square, Volume2 } from "lucide-react";
import { AiVisualPanel, type VisualState } from "@/components/interview/AiVisualPanel";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { apiFetch, getCandidateSessionId, getWsUrl } from "@/lib/api";
import type {
  CandidateQuestion,
  InterviewMessage,
  InterviewProgress,
  InterviewReport,
  InterviewSession,
} from "@/types/interview";

interface VoiceInterviewPanelProps {
  session: InterviewSession;
  messages: InterviewMessage[];
  activeQuestion: CandidateQuestion | null;
  progress: InterviewProgress | null;
  report: InterviewReport | null;
  onRefreshSession: () => Promise<void>;
  onPause: () => Promise<void>;
  onResume: () => Promise<void>;
  onEnd: () => Promise<void>;
}

function arrayBufferToBase64(buffer: ArrayBuffer): string {
  const bytes = new Uint8Array(buffer);
  let binary = "";
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunk));
  }
  return btoa(binary);
}

export function VoiceInterviewPanel({
  session,
  messages,
  activeQuestion,
  progress,
  report,
  onRefreshSession,
  onPause,
  onResume,
  onEnd,
}: VoiceInterviewPanelProps) {
  const candidateSessionId = getCandidateSessionId();
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const wsRef = useRef<WebSocket | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const recStartRef = useRef<number>(0);

  const [visualState, setVisualState] = useState<VisualState>("IDLE");
  const [recording, setRecording] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [transcript, setTranscript] = useState("");
  const [voiceTurnId, setVoiceTurnId] = useState<string | null>(null);
  const [latestTtsB64, setLatestTtsB64] = useState<string>("");
  const [language, setLanguage] = useState<string>("");
  const [error, setError] = useState<string | null>(null);

  const playTtsBase64 = (b64: string) => {
    if (!b64 || !audioRef.current) return;
    setLatestTtsB64(b64);
    audioRef.current.src = `data:audio/mp3;base64,${b64}`;
    audioRef.current.play().catch(() => {});
  };

  useEffect(() => {
    if (session.status !== "IN_PROGRESS") return;
    apiFetch<{ tts_audio_base64?: string | null }>(
      `/api/v1/voice/sessions/${session.id}/tts`,
      {
        method: "POST",
        body: JSON.stringify({ candidate_session_id: candidateSessionId }),
      }
    )
      .then((res) => {
        if (res.tts_audio_base64) {
          playTtsBase64(res.tts_audio_base64);
        }
      })
      .catch(() => {});
  }, [session.id, activeQuestion?.id]);

  useEffect(() => {
    const ws = new WebSocket(getWsUrl(`/api/v1/voice/ws/${session.id}`));
    wsRef.current = ws;

    ws.onmessage = async (event) => {
      try {
        const msg = JSON.parse(event.data);
        if (msg.type === "state") {
          if (msg.state === "LISTENING") setVisualState("LISTENING");
          else if (msg.state === "TRANSCRIBING" || msg.state === "AI_THINKING") setVisualState("THINKING");
        } else if (msg.type === "transcription" && msg.data) {
          setTranscribing(false);
          setVisualState("IDLE");
          setTranscript(msg.data.transcript_text || "");
          setVoiceTurnId(msg.data.voice_turn_id || null);
        } else if (msg.type === "turn_result" && msg.data) {
          setSubmitting(false);
          setTranscript("");
          setVoiceTurnId(null);
          if (msg.data.tts_audio_base64) {
            playTtsBase64(msg.data.tts_audio_base64);
          } else {
            setVisualState("IDLE");
          }
          await onRefreshSession();
        } else if (msg.type === "error") {
          setTranscribing(false);
          setSubmitting(false);
          setVisualState("IDLE");
          setError(msg.detail || "Voice processing error.");
        }
      } catch {
        setError("Malformed WebSocket response.");
      }
    };

    ws.onclose = () => {
      setVisualState("DISCONNECTED");
    };

    return () => {
      ws.close();
      streamRef.current?.getTracks().forEach((t) => t.stop());
    };
  }, [session.id]);

  const startRecording = async () => {
    setError(null);
    if (!navigator.mediaDevices?.getUserMedia) {
      setError("Browser microphone capture is not supported.");
      return;
    }
    if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) {
      setError("Voice WebSocket is not connected.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      const mimeType = MediaRecorder.isTypeSupported("audio/webm") ? "audio/webm" : "";
      const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
      recorderRef.current = recorder;
      recStartRef.current = Date.now();

      wsRef.current.send(
        JSON.stringify({
          type: "start_audio",
          format: "webm",
          language: language || null,
          consent_retain_audio: false,
          idempotency_key: crypto.randomUUID(),
          candidate_session_id: candidateSessionId,
        })
      );

      recorder.ondataavailable = async (e) => {
        if (e.data.size > 0 && wsRef.current?.readyState === WebSocket.OPEN) {
          const buf = await e.data.arrayBuffer();
          wsRef.current.send(
            JSON.stringify({ type: "audio_chunk", data: arrayBufferToBase64(buf) })
          );
        }
      };

      recorder.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        const dur = Math.max(0.5, (Date.now() - recStartRef.current) / 1000);
        if (wsRef.current?.readyState === WebSocket.OPEN) {
          setTranscribing(true);
          wsRef.current.send(JSON.stringify({ type: "end_audio", duration_seconds: dur }));
        }
      };

      recorder.start(400);
      setRecording(true);
      setVisualState("LISTENING");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Microphone permission denied.");
    }
  };

  const stopRecording = () => {
    if (recorderRef.current && recorderRef.current.state !== "inactive") {
      recorderRef.current.stop();
    }
    setRecording(false);
  };

  const submitTranscript = () => {
    if (!activeQuestion || !transcript.trim() || !wsRef.current) return;
    setError(null);
    setSubmitting(true);
    setVisualState("THINKING");
    wsRef.current.send(
      JSON.stringify({
        type: "submit_transcript",
        question_id: activeQuestion.id,
        transcript_text: transcript.trim(),
        voice_turn_id: voiceTurnId,
        generate_tts: true,
        candidate_session_id: candidateSessionId,
      })
    );
  };

  return (
    <div className="space-y-5">
      <audio
        ref={audioRef}
        onPlay={() => setVisualState("SPEAKING")}
        onEnded={() => setVisualState("IDLE")}
        onPause={() => setVisualState("IDLE")}
        className="hidden"
      />

      <Card>
        <CardContent className="flex flex-wrap items-center justify-between gap-3 p-4">
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="indigo">{session.target_role}</Badge>
            <Badge variant="teal">Voice Mode</Badge>
            <Badge variant="neutral">{session.status}</Badge>
            {progress && (
              <span className="text-xs text-[#64748B]">
                Q {progress.current_question_position}/{progress.total_questions}
              </span>
            )}
          </div>
          <div className="flex gap-2">
            {latestTtsB64 && (
              <Button variant="outline" size="sm" onClick={() => playTtsBase64(latestTtsB64)}>
                <Volume2 className="h-3.5 w-3.5" />
                Replay AI Audio
              </Button>
            )}
            {session.status === "IN_PROGRESS" && (
              <Button variant="outline" size="sm" onClick={onPause}>
                <Pause className="h-3.5 w-3.5" />
                Pause
              </Button>
            )}
            {session.status === "PAUSED" && (
              <Button variant="primary" size="sm" onClick={onResume}>
                <Play className="h-3.5 w-3.5" />
                Resume
              </Button>
            )}
            {(session.status === "IN_PROGRESS" || session.status === "PAUSED") && (
              <Button variant="destructive" size="sm" onClick={onEnd}>
                <Square className="h-3.5 w-3.5" />
                End
              </Button>
            )}
          </div>
        </CardContent>
      </Card>

      <AiVisualPanel audioRef={audioRef} visualState={visualState} defaultMode="visualizer" />

      {activeQuestion && session.status === "IN_PROGRESS" && (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">Active Question</CardTitle>
            <CardDescription>{activeQuestion.question_text}</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex flex-wrap items-center gap-3">
              {!recording ? (
                <Button variant="primary" onClick={startRecording} disabled={transcribing || submitting}>
                  <Mic className="h-4 w-4" />
                  Start Speaking
                </Button>
              ) : (
                <Button variant="destructive" onClick={stopRecording}>
                  <Square className="h-4 w-4" />
                  Stop & Transcribe
                </Button>
              )}

              <select
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
                className="rounded-lg border border-[#E2E8F0] bg-white px-2.5 py-1.5 text-xs"
              >
                <option value="">Auto Language (English / Hinglish)</option>
                <option value="en">English (en)</option>
                <option value="hi">Hinglish / Hindi (hi)</option>
              </select>

              {transcribing && (
                <span className="inline-flex items-center gap-1.5 text-xs text-[#6366F1]">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  Transcribing with Whisper...
                </span>
              )}
            </div>

            <div className="space-y-2">
              <label className="block text-xs font-medium text-[#64748B]">
                Review / Edit Transcript Before Submitting
              </label>
              <textarea
                rows={3}
                value={transcript}
                onChange={(e) => setTranscript(e.target.value)}
                placeholder="Your transcribed speech appears here..."
                className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm"
              />
              <Button
                variant="accent"
                onClick={submitTranscript}
                disabled={!transcript.trim() || submitting || recording}
              >
                {submitting ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Processing Voice Turn...
                  </>
                ) : (
                  <>
                    <Send className="h-4 w-4" />
                    Submit Voice Answer
                  </>
                )}
              </Button>
            </div>
          </CardContent>
        </Card>
      )}

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
          {error}
        </div>
      )}

      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-sm">Conversation Transcript</CardTitle>
        </CardHeader>
        <CardContent className="max-h-60 space-y-2 overflow-y-auto text-xs">
          {messages.map((m) => (
            <div key={m.id} className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-2.5">
              <strong className="text-[#111827]">
                {m.role === "candidate" ? "You" : "MockSarthi AI"}:
              </strong>{" "}
              <span className="text-[#0F172A]">{m.content}</span>
            </div>
          ))}
        </CardContent>
      </Card>

      {session.status === "COMPLETED" && report && (
        <Card className="border-emerald-200">
          <CardHeader>
            <CardTitle className="text-base">
              Voice Interview Completed — Score:{" "}
              {report.overall_score != null ? `${report.overall_score.toFixed(1)}/100` : "N/A"}
            </CardTitle>
          </CardHeader>
        </Card>
      )}
    </div>
  );
}
