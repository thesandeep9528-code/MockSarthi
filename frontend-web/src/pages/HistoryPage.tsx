import { useEffect, useState } from "react";
import { Trash2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { apiFetch, getCandidateSessionId } from "@/lib/api";
import type { InterviewSession } from "@/types/interview";

interface RecordingItem {
  id: string;
  recording_type: string;
  recording_state: string;
  duration_seconds?: number | null;
}

interface TranscriptResp {
  segments_corrected?: Array<{ speaker: string; text: string }>;
  segments_original?: Array<{ speaker: string; text: string }>;
}

export function HistoryPage() {
  const candidateSessionId = getCandidateSessionId();
  const [sessions, setSessions] = useState<InterviewSession[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [recordings, setRecordings] = useState<RecordingItem[]>([]);
  const [playbackUrls, setPlaybackUrls] = useState<Record<string, string>>({});
  const [transcript, setTranscript] = useState<Array<{ speaker: string; text: string }>>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<InterviewSession[]>(
      `/api/v1/interviews/sessions?candidate_session_id=${encodeURIComponent(candidateSessionId)}&limit=30`
    )
      .then((list) => {
        setSessions(list);
        if (list.length > 0) setSelectedId(list[0].id);
      })
      .catch((err: Error) => setError(err.message));
  }, [candidateSessionId]);

  useEffect(() => {
    if (!selectedId) return;
    Promise.all([
      apiFetch<RecordingItem[]>(
        `/api/v1/recordings/sessions/${selectedId}?candidate_session_id=${encodeURIComponent(
          candidateSessionId
        )}`
      ).catch(() => []),
      apiFetch<TranscriptResp | null>(
        `/api/v1/recordings/sessions/${selectedId}/transcript?candidate_session_id=${encodeURIComponent(
          candidateSessionId
        )}`
      ).catch(() => null),
    ]).then(([recs, tr]) => {
      setRecordings(recs);
      setTranscript(tr?.segments_corrected || tr?.segments_original || []);
    });
  }, [selectedId, candidateSessionId]);

  const loadPlayback = async (recId: string) => {
    try {
      const res = await apiFetch<{ playback_url: string }>(
        `/api/v1/recordings/${recId}/playback-url?candidate_session_id=${encodeURIComponent(
          candidateSessionId
        )}`
      );
      setPlaybackUrls((prev) => ({ ...prev, [recId]: res.playback_url }));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to get playback URL.");
    }
  };

  const deleteRecording = async (recId: string) => {
    try {
      await apiFetch(
        `/api/v1/recordings/${recId}?candidate_session_id=${encodeURIComponent(candidateSessionId)}`,
        { method: "DELETE" }
      );
      setRecordings((prev) => prev.filter((r) => r.id !== recId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete recording.");
    }
  };

  return (
    <div className="space-y-6">
      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
          {error}
        </div>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Interview History ({sessions.length})</CardTitle>
          <CardDescription>Select a session to inspect recordings and consented transcripts</CardDescription>
        </CardHeader>
        <CardContent className="space-y-2">
          {sessions.length === 0 ? (
            <p className="text-xs text-[#64748B]">No interview sessions found for this candidate.</p>
          ) : (
            sessions.map((s) => (
              <div
                key={s.id}
                onClick={() => setSelectedId(s.id)}
                className={`flex cursor-pointer items-center justify-between rounded-lg border p-3 text-sm transition-colors ${
                  selectedId === s.id
                    ? "border-[#6366F1] bg-indigo-50/50"
                    : "border-[#E2E8F0] bg-white hover:bg-[#F8FAFC]"
                }`}
              >
                <div>
                  <p className="font-medium text-[#0F172A]">{s.target_role}</p>
                  <p className="text-xs text-[#64748B]">
                    {s.category} · {s.difficulty} · {s.communication_mode.toUpperCase()} ·{" "}
                    {new Date(s.created_at).toLocaleString()}
                  </p>
                </div>
                <Badge variant={s.status === "COMPLETED" ? "success" : "indigo"}>{s.status}</Badge>
              </div>
            ))
          )}
        </CardContent>
      </Card>

      {selectedId && (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Saved Recordings</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              {recordings.length === 0 ? (
                <p className="text-[#64748B]">No recordings stored for this session.</p>
              ) : (
                recordings.map((r) => (
                  <div key={r.id} className="space-y-2 rounded-lg border border-[#E2E8F0] p-3">
                    <div className="flex items-center justify-between">
                      <span className="font-medium">
                        {r.recording_type.toUpperCase()} ({r.recording_state})
                      </span>
                      <div className="flex gap-2">
                        <Button variant="outline" size="sm" onClick={() => loadPlayback(r.id)}>
                          Play
                        </Button>
                        <Button variant="ghost" size="sm" onClick={() => deleteRecording(r.id)}>
                          <Trash2 className="h-3.5 w-3.5 text-red-600" />
                        </Button>
                      </div>
                    </div>
                    {playbackUrls[r.id] && (
                      <video src={playbackUrls[r.id]} controls className="max-h-48 w-full rounded bg-black" />
                    )}
                  </div>
                ))
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Transcript Archive</CardTitle>
            </CardHeader>
            <CardContent className="max-h-72 space-y-2 overflow-y-auto text-xs">
              {transcript.length === 0 ? (
                <p className="text-[#64748B]">No consented transcript stored for this session.</p>
              ) : (
                transcript.map((seg, i) => (
                  <div key={i} className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-2.5">
                    <strong>{seg.speaker}:</strong> {seg.text}
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
