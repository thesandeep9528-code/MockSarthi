import { useEffect, useRef, useState } from "react";
import {
  Camera,
  CameraOff,
  Loader2,
  Mic,
  MicOff,
  PhoneCall,
  PhoneOff,
  Send,
  Square,
  Volume2,
} from "lucide-react";
import { AiVisualPanel, type VisualState } from "@/components/interview/AiVisualPanel";
import { RecordingControls } from "@/components/interview/RecordingControls";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { apiFetch, getCandidateSessionId, getWsUrl } from "@/lib/api";
import type {
  CandidateQuestion,
  InterviewProgress,
  InterviewReport,
  InterviewSession,
} from "@/types/interview";

interface VideoInterviewPanelProps {
  session: InterviewSession;
  activeQuestion: CandidateQuestion | null;
  progress: InterviewProgress | null;
  report: InterviewReport | null;
  onRefreshSession: () => Promise<void>;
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

export function VideoInterviewPanel({
  session,
  activeQuestion,
  progress,
  report,
  onRefreshSession,
  onEnd,
}: VideoInterviewPanelProps) {
  const candidateSessionId = getCandidateSessionId();
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const localStreamRef = useRef<MediaStream | null>(null);
  const pcRef = useRef<RTCPeerConnection | null>(null);
  const videoWsRef = useRef<WebSocket | null>(null);
  const voiceWsRef = useRef<WebSocket | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const recStartRef = useRef<number>(0);

  const [webrtcState, setWebrtcState] = useState("Disconnected");
  const [camEnabled, setCamEnabled] = useState(false);
  const [micMuted, setMicMuted] = useState(false);
  const [visualState, setVisualState] = useState<VisualState>("IDLE");
  const [recordingAnswer, setRecordingAnswer] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [transcript, setTranscript] = useState("");
  const [voiceTurnId, setVoiceTurnId] = useState<string | null>(null);
  const [latestTtsB64, setLatestTtsB64] = useState("");
  const [error, setError] = useState<string | null>(null);

  const playTts = (b64: string) => {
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
        if (res.tts_audio_base64) playTts(res.tts_audio_base64);
      })
      .catch(() => {});
  }, [session.id, activeQuestion?.id]);

  useEffect(() => {
    const voiceWs = new WebSocket(getWsUrl(`/api/v1/voice/ws/${session.id}`));
    voiceWsRef.current = voiceWs;

    voiceWs.onmessage = async (event) => {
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
        if (msg.data.tts_audio_base64) playTts(msg.data.tts_audio_base64);
        else setVisualState("IDLE");
        await onRefreshSession();
      } else if (msg.type === "error") {
        setTranscribing(false);
        setSubmitting(false);
        setVisualState("IDLE");
        setError(msg.detail || "Voice processing error.");
      }
    };

    return () => {
      voiceWs.close();
      videoWsRef.current?.close();
      pcRef.current?.close();
      localStreamRef.current?.getTracks().forEach((t) => t.stop());
    };
  }, [session.id]);

  const joinVideoCall = async () => {
    setError(null);
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: true });
      localStreamRef.current = stream;
      if (videoRef.current) videoRef.current.srcObject = stream;
      setCamEnabled(true);
      setMicMuted(false);

      const cfg = await apiFetch<{ ice_servers: RTCIceServer[] }>("/api/v1/video/config");
      const pc = new RTCPeerConnection({ iceServers: cfg.ice_servers });
      pcRef.current = pc;
      stream.getTracks().forEach((track) => pc.addTrack(track, stream));

      const vws = new WebSocket(getWsUrl(`/api/v1/video/ws/${session.id}`));
      videoWsRef.current = vws;

      let connectionId: string | null = null;

      pc.onicecandidate = (e) => {
        if (e.candidate && vws.readyState === WebSocket.OPEN) {
          vws.send(
            JSON.stringify({
              type: "ice_candidate",
              connection_id: connectionId,
              candidate: e.candidate.candidate,
              sdp_mid: e.candidate.sdpMid,
              sdp_mline_index: e.candidate.sdpMLineIndex,
              candidate_session_id: candidateSessionId,
            })
          );
        }
      };

      pc.onconnectionstatechange = () => {
        setWebrtcState(pc.connectionState || "connecting");
      };

      vws.onopen = async () => {
        const offer = await pc.createOffer();
        await pc.setLocalDescription(offer);
        vws.send(
          JSON.stringify({
            type: "offer",
            sdp: offer.sdp || "",
            camera_available: true,
            camera_enabled: true,
            mic_available: true,
            mic_muted: false,
            candidate_session_id: candidateSessionId,
          })
        );
      };

      vws.onmessage = async (event) => {
        const msg = JSON.parse(event.data);
        if (msg.type === "answer" && msg.data) {
          connectionId = msg.data.connection_id;
          setWebrtcState("Connected (Signaling Active)");
          if (msg.data.sdp) {
            await pc.setRemoteDescription({ type: "answer", sdp: msg.data.sdp }).catch(() => {});
          }
        }
      };
    } catch (err) {
      setError(err instanceof Error ? err.message : "Camera/Microphone permission denied.");
    }
  };

  const toggleCamera = () => {
    const stream = localStreamRef.current;
    if (!stream) return;
    const next = !camEnabled;
    stream.getVideoTracks().forEach((t) => {
      t.enabled = next;
    });
    setCamEnabled(next);
  };

  const toggleMic = () => {
    const stream = localStreamRef.current;
    if (!stream) return;
    const nextMuted = !micMuted;
    stream.getAudioTracks().forEach((t) => {
      t.enabled = !nextMuted;
    });
    setMicMuted(nextMuted);
  };

  const startSpeakingAnswer = async () => {
    if (!voiceWsRef.current || voiceWsRef.current.readyState !== WebSocket.OPEN) {
      setError("Voice transport is not connected.");
      return;
    }
    try {
      const audioOnly =
        localStreamRef.current && localStreamRef.current.getAudioTracks().length > 0
          ? new MediaStream(localStreamRef.current.getAudioTracks())
          : await navigator.mediaDevices.getUserMedia({ audio: true });

      const recorder = new MediaRecorder(audioOnly);
      recorderRef.current = recorder;
      recStartRef.current = Date.now();

      voiceWsRef.current.send(
        JSON.stringify({
          type: "start_audio",
          format: "webm",
          consent_retain_audio: false,
          idempotency_key: crypto.randomUUID(),
          candidate_session_id: candidateSessionId,
        })
      );

      recorder.ondataavailable = async (e) => {
        if (e.data.size > 0 && voiceWsRef.current?.readyState === WebSocket.OPEN) {
          const buf = await e.data.arrayBuffer();
          voiceWsRef.current.send(
            JSON.stringify({ type: "audio_chunk", data: arrayBufferToBase64(buf) })
          );
        }
      };
      recorder.onstop = () => {
        const dur = Math.max(0.5, (Date.now() - recStartRef.current) / 1000);
        if (voiceWsRef.current?.readyState === WebSocket.OPEN) {
          setTranscribing(true);
          voiceWsRef.current.send(JSON.stringify({ type: "end_audio", duration_seconds: dur }));
        }
      };

      recorder.start(400);
      setRecordingAnswer(true);
      setVisualState("LISTENING");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start audio capture.");
    }
  };

  const stopSpeakingAnswer = () => {
    if (recorderRef.current && recorderRef.current.state !== "inactive") {
      recorderRef.current.stop();
    }
    setRecordingAnswer(false);
  };

  const submitAnswer = () => {
    if (!activeQuestion || !transcript.trim() || !voiceWsRef.current) return;
    setSubmitting(true);
    setVisualState("THINKING");
    voiceWsRef.current.send(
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

  const handleEndCall = async () => {
    pcRef.current?.close();
    localStreamRef.current?.getTracks().forEach((t) => t.stop());
    setCamEnabled(false);
    setWebrtcState("Disconnected");
    await onEnd();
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
            <Badge variant="teal">WebRTC: {webrtcState}</Badge>
            {progress && (
              <span className="text-xs text-[#64748B]">
                Q {progress.current_question_position}/{progress.total_questions}
              </span>
            )}
          </div>

          <div className="flex flex-wrap gap-2">
            <Button variant="primary" size="sm" onClick={joinVideoCall}>
              <PhoneCall className="h-3.5 w-3.5" />
              Join Video Call
            </Button>
            <Button variant="outline" size="sm" onClick={toggleCamera} disabled={!localStreamRef.current}>
              {camEnabled ? <Camera className="h-3.5 w-3.5" /> : <CameraOff className="h-3.5 w-3.5" />}
              {camEnabled ? "Camera On" : "Camera Off"}
            </Button>
            <Button variant="outline" size="sm" onClick={toggleMic} disabled={!localStreamRef.current}>
              {micMuted ? <MicOff className="h-3.5 w-3.5" /> : <Mic className="h-3.5 w-3.5" />}
              {micMuted ? "Unmute" : "Mute"}
            </Button>
            {latestTtsB64 && (
              <Button variant="outline" size="sm" onClick={() => playTts(latestTtsB64)}>
                <Volume2 className="h-3.5 w-3.5" />
                Replay AI
              </Button>
            )}
            <Button variant="destructive" size="sm" onClick={handleEndCall}>
              <PhoneOff className="h-3.5 w-3.5" />
              End Call
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* Two-Person Video Call Layout */}
      <div className="grid gap-4 lg:grid-cols-2">
        <AiVisualPanel audioRef={audioRef} visualState={visualState} defaultMode="avatar" />

        <div className="rounded-xl border border-[#E2E8F0] bg-[#111827] p-4 text-white">
          <div className="mb-3 flex items-center justify-between">
            <span className="text-xs font-semibold text-slate-200">Candidate Webcam</span>
            <Badge variant={camEnabled ? "teal" : "neutral"}>
              {camEnabled ? "Camera Active" : "Camera Off"}
            </Badge>
          </div>
          <div className="relative flex h-56 items-center justify-center overflow-hidden rounded-lg bg-slate-900">
            <video
              ref={videoRef}
              autoPlay
              muted
              playsInline
              className={`h-full w-full object-cover ${camEnabled ? "block" : "hidden"}`}
            />
            {!camEnabled && (
              <p className="text-xs text-slate-400">
                Click <strong>Join Video Call</strong> to enable your webcam. Video frames stay local.
              </p>
            )}
          </div>
        </div>
      </div>

      {activeQuestion && session.status === "IN_PROGRESS" && (
        <Card>
          <CardHeader className="pb-2">
            <CardTitle className="text-sm">Active Question</CardTitle>
            <CardDescription>{activeQuestion.question_text}</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="flex flex-wrap items-center gap-3">
              {!recordingAnswer ? (
                <Button variant="primary" size="sm" onClick={startSpeakingAnswer} disabled={transcribing || submitting}>
                  <Mic className="h-3.5 w-3.5" />
                  Speak Answer
                </Button>
              ) : (
                <Button variant="destructive" size="sm" onClick={stopSpeakingAnswer}>
                  <Square className="h-3.5 w-3.5" />
                  Stop & Transcribe
                </Button>
              )}
              {transcribing && (
                <span className="inline-flex items-center gap-1.5 text-xs text-[#6366F1]">
                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  Transcribing...
                </span>
              )}
            </div>

            <textarea
              rows={3}
              value={transcript}
              onChange={(e) => setTranscript(e.target.value)}
              placeholder="Reviewed transcript appears here..."
              className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm"
            />
            <Button
              variant="accent"
              size="sm"
              onClick={submitAnswer}
              disabled={!transcript.trim() || submitting || recordingAnswer}
            >
              <Send className="h-3.5 w-3.5" />
              Submit Video Answer
            </Button>
          </CardContent>
        </Card>
      )}

      <RecordingControls sessionId={session.id} defaultType="video" />

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
          {error}
        </div>
      )}

      {session.status === "COMPLETED" && report && (
        <Card className="border-emerald-200">
          <CardHeader>
            <CardTitle className="text-base">
              Video Interview Completed — Score:{" "}
              {report.overall_score != null ? `${report.overall_score.toFixed(1)}/100` : "N/A"}
            </CardTitle>
          </CardHeader>
        </Card>
      )}
    </div>
  );
}
