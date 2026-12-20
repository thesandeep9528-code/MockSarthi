import { useEffect, useState } from "react";
import { Award, CheckCircle2, Lock, Play, RefreshCw, Video } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { apiFetch, getCandidateSessionId } from "@/lib/api";
import type { CommunicationMode, InterviewSession } from "@/types/interview";

interface HiringRoundView {
  id: string;
  round_number: number;
  round_name: string;
  round_category: string;
  round_focus: string;
  communication_mode: string;
  status: string;
  round_score?: number | null;
  round_passed?: boolean | null;
  interview_session_id?: string | null;
}

interface HiringDrive {
  id: string;
  company_name: string;
  target_role: string;
  communication_mode: string;
  status: string;
  current_round_number: number;
  overall_score?: number | null;
  hiring_decision: string;
  rounds: HiringRoundView[];
}

interface HiringDriveSectionProps {
  resumes: Array<{ id: string; original_filename: string }>;
  jds: Array<{ id: string; company_name: string; job_title: string }>;
  onLaunchSession: (sessionId: string) => Promise<void>;
}

type DriveModePreset = "hybrid_video" | "all_video" | "all_voice" | "all_text";

export function HiringDriveSection({
  resumes,
  jds,
  onLaunchSession,
}: HiringDriveSectionProps) {
  const candidateSessionId = getCandidateSessionId();
  const [drives, setDrives] = useState<HiringDrive[]>([]);
  const [selectedDriveId, setSelectedDriveId] = useState("");
  const [resumeId, setResumeId] = useState(resumes[0]?.id ?? "");
  const [jdId, setJdId] = useState("");
  const [companyName, setCompanyName] = useState("Target Tech Co.");
  const [targetRole, setTargetRole] = useState("GenAI Software Engineer");
  const [modePreset, setModePreset] = useState<DriveModePreset>("hybrid_video");
  const [roundModes, setRoundModes] = useState<Record<number, CommunicationMode>>({});
  const [questionsPerRound, setQuestionsPerRound] = useState(3);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    if (resumes.length > 0 && !resumeId) setResumeId(resumes[0].id);
  }, [resumes, resumeId]);

  const loadDrives = async (selectId?: string) => {
    try {
      const list = await apiFetch<HiringDrive[]>(
        `/api/v1/hiring-drives?candidate_session_id=${encodeURIComponent(candidateSessionId)}&limit=10`
      );
      setDrives(list);
      const target = selectId || selectedDriveId || (list[0]?.id ?? "");
      if (target) setSelectedDriveId(target);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load hiring drives.");
    }
  };

  useEffect(() => {
    loadDrives();
  }, [candidateSessionId]);

  const activeDrive = drives.find((d) => d.id === selectedDriveId) ?? drives[0] ?? null;

  const handleCreate = async () => {
    if (!resumeId) {
      setError("Upload and analyze a resume first.");
      return;
    }
    setBusy(true);
    setError(null);
    const round1Mode: CommunicationMode =
      modePreset === "all_video" ? "video" : modePreset === "all_voice" ? "voice" : "text";
    const rounds2To5Mode: CommunicationMode =
      modePreset === "hybrid_video" || modePreset === "all_video"
        ? "video"
        : modePreset === "all_voice"
        ? "voice"
        : "text";

    try {
      const created = await apiFetch<HiringDrive>("/api/v1/hiring-drives", {
        method: "POST",
        body: JSON.stringify({
          resume_id: resumeId,
          jd_analysis_id: jdId || null,
          company_name: companyName.trim() || "Target Tech Co.",
          target_role: targetRole.trim() || "GenAI Software Engineer",
          communication_mode: round1Mode,
          interview_rounds_mode: rounds2To5Mode,
          difficulty: "Adaptive",
          feedback_mode: "simulation",
          enable_followups: true,
          questions_per_round: Number(questionsPerRound),
          candidate_session_id: candidateSessionId,
        }),
      });
      setNotice(`Created 5-round hiring simulation for ${created.company_name}.`);
      await loadDrives(created.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create hiring simulation.");
    } finally {
      setBusy(false);
    }
  };

  const handleStartRound = async (rnd: HiringRoundView) => {
    if (!activeDrive) return;
    setBusy(true);
    setError(null);
    const chosenMode =
      roundModes[rnd.round_number] ??
      ((rnd.round_number >= 2 && rnd.communication_mode === "text"
        ? "video"
        : rnd.communication_mode) as CommunicationMode);
    try {
      const modeQuery = rnd.status === "READY" ? `&communication_mode=${chosenMode}` : "";
      const res = await apiFetch<{ session: InterviewSession }>(
        `/api/v1/hiring-drives/${activeDrive.id}/rounds/${rnd.round_number}/start?candidate_session_id=${encodeURIComponent(
          candidateSessionId
        )}${modeQuery}`,
        { method: "POST" }
      );
      await onLaunchSession(res.session.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start round.");
    } finally {
      setBusy(false);
    }
  };

  const handleAdvanceRound = async (roundNumber: number) => {
    if (!activeDrive) return;
    setBusy(true);
    setError(null);
    try {
      const res = await apiFetch<{ message: string }>(
        `/api/v1/hiring-drives/${activeDrive.id}/rounds/${roundNumber}/advance?candidate_session_id=${encodeURIComponent(
          candidateSessionId
        )}`,
        { method: "POST" }
      );
      setNotice(res.message);
      await loadDrives(activeDrive.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Complete the round interview before advancing.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>Create 5-Round Company Hiring Simulation</CardTitle>
          <CardDescription>
            Round 1 Online Assessment + Rounds 2–5 live Video Call / Voice / Text interviews powered by the shared interview engine.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-3">
            <div>
              <label className="mb-1 block text-xs font-medium text-[#64748B]">Resume</label>
              <select
                value={resumeId}
                onChange={(e) => setResumeId(e.target.value)}
                className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm"
              >
                {resumes.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.original_filename}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[#64748B]">Company Name</label>
              <input
                value={companyName}
                onChange={(e) => setCompanyName(e.target.value)}
                className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[#64748B]">Target Role</label>
              <input
                value={targetRole}
                onChange={(e) => setTargetRole(e.target.value)}
                className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[#64748B]">Optional JD</label>
              <select
                value={jdId}
                onChange={(e) => setJdId(e.target.value)}
                className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm"
              >
                <option value="">None (Resume-Only)</option>
                {jds.map((j) => (
                  <option key={j.id} value={j.id}>
                    {j.company_name} — {j.job_title}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[#64748B]">Interview Mode</label>
              <select
                value={modePreset}
                onChange={(e) => setModePreset(e.target.value as DriveModePreset)}
                className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm"
              >
                <option value="hybrid_video">Realistic (R1 Text OA + R2–R5 Video Call)</option>
                <option value="all_video">All Rounds Video Call</option>
                <option value="all_voice">All Rounds Voice</option>
                <option value="all_text">All Rounds Text</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[#64748B]">Questions / Round</label>
              <input
                type="number"
                min={1}
                max={6}
                value={questionsPerRound}
                onChange={(e) => setQuestionsPerRound(Number(e.target.value))}
                className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm"
              />
            </div>
          </div>

          <Button variant="primary" onClick={handleCreate} disabled={busy}>
            <Award className="h-4 w-4" />
            Create 5-Round Simulation
          </Button>
          {notice && <p className="text-xs text-emerald-700">{notice}</p>}
          {error && <p className="text-xs text-red-600">{error}</p>}
        </CardContent>
      </Card>

      {activeDrive && (
        <Card>
          <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-3">
            <div>
              <CardTitle>
                {activeDrive.company_name} — {activeDrive.target_role}
              </CardTitle>
              <CardDescription>
                Status: {activeDrive.status} · Decision: {activeDrive.hiring_decision}
                {activeDrive.overall_score != null
                  ? ` · Overall: ${activeDrive.overall_score.toFixed(1)}/100`
                  : ""}
              </CardDescription>
            </div>
            {drives.length > 1 && (
              <select
                value={activeDrive.id}
                onChange={(e) => setSelectedDriveId(e.target.value)}
                className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs"
              >
                {drives.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.company_name} — {d.target_role} ({d.status})
                  </option>
                ))}
              </select>
            )}
          </CardHeader>
          <CardContent className="space-y-3">
            {activeDrive.rounds.map((rnd) => {
              const effectiveMode =
                roundModes[rnd.round_number] ??
                ((rnd.round_number >= 2 && rnd.status === "READY" && rnd.communication_mode === "text"
                  ? "video"
                  : rnd.communication_mode) as CommunicationMode);

              return (
                <div
                  key={rnd.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-[#0F172A]">
                        Round {rnd.round_number}: {rnd.round_name}
                      </span>
                      <Badge
                        variant={
                          rnd.status === "COMPLETED"
                            ? "success"
                            : rnd.status === "IN_PROGRESS"
                            ? "indigo"
                            : rnd.status === "READY"
                            ? "teal"
                            : "neutral"
                        }
                      >
                        {rnd.status}
                      </Badge>
                      <Badge variant="neutral">
                        {rnd.communication_mode === "video"
                          ? "Video Call"
                          : rnd.communication_mode === "voice"
                          ? "Voice"
                          : "Text"}
                      </Badge>
                      {rnd.round_score != null && (
                        <Badge variant="indigo">{rnd.round_score.toFixed(1)}/100</Badge>
                      )}
                    </div>
                    <p className="text-xs text-[#64748B]">
                      {rnd.round_category} · {rnd.round_focus}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    {rnd.status === "LOCKED" && (
                      <span className="inline-flex items-center gap-1 text-xs text-[#64748B]">
                        <Lock className="h-3.5 w-3.5" /> Locked
                      </span>
                    )}
                    {rnd.status === "READY" && (
                      <select
                        value={effectiveMode}
                        onChange={(e) =>
                          setRoundModes((prev) => ({
                            ...prev,
                            [rnd.round_number]: e.target.value as CommunicationMode,
                          }))
                        }
                        aria-label={`Mode for Round ${rnd.round_number}`}
                        className="rounded-lg border border-[#E2E8F0] bg-white px-2.5 py-1.5 text-xs font-medium text-[#0F172A]"
                      >
                        <option value="video">Video Call</option>
                        <option value="voice">Voice</option>
                        <option value="text">Text</option>
                      </select>
                    )}
                    {(rnd.status === "READY" || rnd.status === "IN_PROGRESS") && (
                      <Button
                        variant={effectiveMode === "video" ? "accent" : "primary"}
                        size="sm"
                        disabled={busy}
                        onClick={() => handleStartRound(rnd)}
                      >
                        {effectiveMode === "video" ? (
                          <Video className="h-3.5 w-3.5" />
                        ) : (
                          <Play className="h-3.5 w-3.5" />
                        )}
                        {rnd.status === "IN_PROGRESS"
                          ? "Resume Round"
                          : effectiveMode === "video"
                          ? "Join Video Round"
                          : "Start Round"}
                      </Button>
                    )}
                    {rnd.status === "IN_PROGRESS" && (
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={busy}
                        onClick={() => handleAdvanceRound(rnd.round_number)}
                      >
                        <RefreshCw className="h-3.5 w-3.5" />
                        Sync & Unlock Next
                      </Button>
                    )}
                    {rnd.status === "COMPLETED" && (
                      <span className="inline-flex items-center gap-1 text-xs font-medium text-emerald-700">
                        <CheckCircle2 className="h-4 w-4" /> Completed
                      </span>
                    )}
                  </div>
                </div>
              );
            })}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
