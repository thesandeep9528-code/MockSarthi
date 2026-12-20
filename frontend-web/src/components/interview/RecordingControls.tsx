import { useRef, useState } from "react";
import { Pause, Play, Radio, Square, Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { apiFetch, getCandidateSessionId } from "@/lib/api";

interface RecordingControlsProps {
  sessionId: string;
  defaultType?: "audio" | "video";
}

interface RecordingMeta {
  id: string;
  recording_state: string;
  recording_type: string;
  duration_seconds?: number | null;
}

export function RecordingControls({
  sessionId,
  defaultType = "video",
}: RecordingControlsProps) {
  const candidateSessionId = getCandidateSessionId();
  const [recType, setRecType] = useState<"audio" | "video">(defaultType);
  const [consentGranted, setConsentGranted] = useState(false);
  const [recState, setRecState] = useState<string>("NOT_STARTED");
  const [recordingId, setRecordingId] = useState<string | null>(null);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [playbackUrl, setPlaybackUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const timerRef = useRef<number | null>(null);

  const stopTimer = () => {
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
  };

  const handleStart = async () => {
    setError(null);
    if (!consentGranted) {
      setError("Explicit recording consent is required before starting.");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia(
        recType === "video" ? { video: true, audio: true } : { audio: true }
      );
      streamRef.current = stream;

      const started = await apiFetch<RecordingMeta>(
        `/api/v1/recordings/sessions/${sessionId}/start`,
        {
          method: "POST",
          body: JSON.stringify({
            recording_type: recType,
            consent_granted: true,
            candidate_session_id: candidateSessionId,
          }),
        }
      );
      setRecordingId(started.id);
      chunksRef.current = [];
      const mr = new MediaRecorder(stream);
      mediaRecorderRef.current = mr;

      mr.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data);
      };

      mr.onstop = async () => {
        stopTimer();
        stream.getTracks().forEach((t) => t.stop());
        setRecState("UPLOADING");
        try {
          const mime = recType === "video" ? "video/webm" : "audio/webm";
          const blob = new Blob(chunksRef.current, { type: mime });
          const form = new FormData();
          form.append("media", blob, `recording_${started.id}.${recType === "video" ? "webm" : "webm"}`);
          form.append("duration_seconds", String(elapsedSec));
          form.append("candidate_session_id", candidateSessionId);

          await apiFetch<RecordingMeta>(`/api/v1/recordings/${started.id}/upload`, {
            method: "POST",
            body: form,
          });
          setRecState("SAVED");

          const urlRes = await apiFetch<{ playback_url: string }>(
            `/api/v1/recordings/${started.id}/playback-url?candidate_session_id=${encodeURIComponent(
              candidateSessionId
            )}`
          );
          setPlaybackUrl(urlRes.playback_url);
        } catch (uploadErr) {
          setRecState("FAILED");
          setError(uploadErr instanceof Error ? uploadErr.message : "Recording upload failed.");
        }
      };

      mr.start(1000);
      setElapsedSec(0);
      setRecState("RECORDING");
      timerRef.current = window.setInterval(() => setElapsedSec((s) => s + 1), 1000);
    } catch (err) {
      setRecState("FAILED");
      setError(err instanceof Error ? err.message : "Unable to start recording.");
    }
  };

  const handlePause = async () => {
    if (!recordingId || !mediaRecorderRef.current) return;
    mediaRecorderRef.current.pause();
    stopTimer();
    setRecState("PAUSED");
    await apiFetch(`/api/v1/recordings/${recordingId}/state`, {
      method: "POST",
      body: JSON.stringify({
        target_state: "PAUSED",
        duration_seconds: elapsedSec,
        candidate_session_id: candidateSessionId,
      }),
    }).catch(() => {});
  };

  const handleResume = async () => {
    if (!recordingId || !mediaRecorderRef.current) return;
    mediaRecorderRef.current.resume();
    setRecState("RECORDING");
    timerRef.current = window.setInterval(() => setElapsedSec((s) => s + 1), 1000);
    await apiFetch(`/api/v1/recordings/${recordingId}/state`, {
      method: "POST",
      body: JSON.stringify({
        target_state: "RECORDING",
        duration_seconds: elapsedSec,
        candidate_session_id: candidateSessionId,
      }),
    }).catch(() => {});
  };

  const handleStop = () => {
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== "inactive") {
      mediaRecorderRef.current.stop();
    }
  };

  const handleDelete = async () => {
    if (!recordingId) return;
    try {
      await apiFetch(
        `/api/v1/recordings/${recordingId}?candidate_session_id=${encodeURIComponent(
          candidateSessionId
        )}`,
        { method: "DELETE" }
      );
      setRecordingId(null);
      setPlaybackUrl(null);
      setRecState("NOT_STARTED");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete recording.");
    }
  };

  return (
    <div className="rounded-xl border border-[#E2E8F0] bg-white p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          {recState === "RECORDING" && (
            <span className="inline-block h-2.5 w-2.5 animate-pulse rounded-full bg-red-600" />
          )}
          <span className="text-sm font-semibold text-[#0F172A]">Session Recording</span>
          <Badge variant={recState === "RECORDING" ? "danger" : recState === "SAVED" ? "success" : "neutral"}>
            {recState}
          </Badge>
        </div>
        <span className="font-mono text-xs text-[#64748B]">
          {String(Math.floor(elapsedSec / 60)).padStart(2, "0")}:
          {String(elapsedSec % 60).padStart(2, "0")}
        </span>
      </div>

      <div className="flex flex-wrap items-center gap-4 text-xs text-[#0F172A]">
        <select
          value={recType}
          onChange={(e) => setRecType(e.target.value as "audio" | "video")}
          disabled={recState === "RECORDING" || recState === "PAUSED"}
          className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-1.5"
        >
          <option value="video">Video + Audio Recording</option>
          <option value="audio">Audio-Only Recording</option>
        </select>

        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            checked={consentGranted}
            onChange={(e) => setConsentGranted(e.target.checked)}
            disabled={recState === "RECORDING" || recState === "PAUSED"}
          />
          I explicitly consent to private recording for playback (never auto-recorded).
        </label>
      </div>

      <div className="flex flex-wrap gap-2">
        <Button
          variant="destructive"
          size="sm"
          onClick={handleStart}
          disabled={!consentGranted || recState === "RECORDING" || recState === "PAUSED"}
        >
          <Radio className="h-3.5 w-3.5" />
          Start Recording
        </Button>
        {recState === "RECORDING" && (
          <Button variant="outline" size="sm" onClick={handlePause}>
            <Pause className="h-3.5 w-3.5" />
            Pause
          </Button>
        )}
        {recState === "PAUSED" && (
          <Button variant="primary" size="sm" onClick={handleResume}>
            <Play className="h-3.5 w-3.5" />
            Resume
          </Button>
        )}
        {(recState === "RECORDING" || recState === "PAUSED") && (
          <Button variant="default" size="sm" onClick={handleStop}>
            <Square className="h-3.5 w-3.5" />
            Stop & Save
          </Button>
        )}
        {recState === "SAVED" && recordingId && (
          <Button variant="outline" size="sm" onClick={handleDelete}>
            <Trash2 className="h-3.5 w-3.5 text-red-600" />
            Delete Recording
          </Button>
        )}
      </div>

      {playbackUrl && (
        <div className="pt-2">
          {recType === "video" ? (
            <video src={playbackUrl} controls className="max-h-56 w-full rounded-lg bg-black" />
          ) : (
            <audio src={playbackUrl} controls className="w-full" />
          )}
        </div>
      )}

      {error && <p className="text-xs text-red-600">{error}</p>}
    </div>
  );
}
