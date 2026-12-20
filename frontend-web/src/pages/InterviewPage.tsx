import { useEffect, useState } from "react";
import { Layers, Loader2, MessageSquare, Mic, Play, RotateCcw, Video } from "lucide-react";
import { HiringDriveSection } from "@/components/interview/HiringDriveSection";
import { TextInterviewPanel } from "@/components/interview/TextInterviewPanel";
import { VideoInterviewPanel } from "@/components/interview/VideoInterviewPanel";
import { VoiceInterviewPanel } from "@/components/interview/VoiceInterviewPanel";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { apiFetch, getCandidateSessionId } from "@/lib/api";
import type {
  CandidateQuestion,
  CommunicationMode,
  EvaluationItem,
  FeedbackMode,
  InterviewMessage,
  InterviewProgress,
  InterviewReport,
  InterviewSession,
  InterviewTurnResponse,
} from "@/types/interview";

const ACTIVE_INTERVIEW_KEY = "mocksarthi_active_interview_id";

const CATEGORIES = [
  "Technical",
  "Project-Based",
  "Coding",
  "Problem-Solving",
  "HR",
  "Behavioral",
  "Scenario-Based",
  "Mixed",
] as const;

const DIFFICULTIES = ["Easy", "Medium", "Hard", "Adaptive"] as const;

interface ResumeSummary {
  id: string;
  original_filename: string;
  processing_status: string;
}

interface JDSummary {
  id: string;
  company_name: string;
  job_title: string;
  processing_status: string;
}

export function InterviewPage() {
  const candidateSessionId = getCandidateSessionId();

  const [resumes, setResumes] = useState<ResumeSummary[]>([]);
  const [jds, setJds] = useState<JDSummary[]>([]);
  const [recentSessions, setRecentSessions] = useState<InterviewSession[]>([]);

  // Configuration state
  const [resumeId, setResumeId] = useState("");
  const [jdId, setJdId] = useState("");
  const [targetRole, setTargetRole] = useState("Python Developer");
  const [category, setCategory] = useState<string>("Mixed");
  const [difficulty, setDifficulty] = useState<string>("Adaptive");
  const [questionCount, setQuestionCount] = useState(4);
  const [durationMinutes, setDurationMinutes] = useState(20);
  const [feedbackMode, setFeedbackMode] = useState<FeedbackMode>("simulation");
  const [enableFollowups, setEnableFollowups] = useState(true);
  const [commMode, setCommMode] = useState<CommunicationMode>("text");
  const [interviewScope, setInterviewScope] = useState<"single" | "hiring_drive">("single");

  // Active session state
  const [activeSession, setActiveSession] = useState<InterviewSession | null>(null);
  const [messages, setMessages] = useState<InterviewMessage[]>([]);
  const [activeQuestion, setActiveQuestion] = useState<CandidateQuestion | null>(null);
  const [progress, setProgress] = useState<InterviewProgress | null>(null);
  const [evaluations, setEvaluations] = useState<EvaluationItem[]>([]);
  const [report, setReport] = useState<InterviewReport | null>(null);

  const [starting, setStarting] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadSessionState = async (sessionId: string) => {
    try {
      const [sess, hist, prog] = await Promise.all([
        apiFetch<InterviewSession>(
          `/api/v1/interviews/sessions/${sessionId}?candidate_session_id=${encodeURIComponent(
            candidateSessionId
          )}`
        ),
        apiFetch<InterviewMessage[]>(
          `/api/v1/interviews/sessions/${sessionId}/history?candidate_session_id=${encodeURIComponent(
            candidateSessionId
          )}`
        ),
        apiFetch<InterviewProgress>(
          `/api/v1/interviews/sessions/${sessionId}/progress?candidate_session_id=${encodeURIComponent(
            candidateSessionId
          )}`
        ),
      ]);
      setActiveSession(sess);
      setMessages(hist);
      setProgress(prog);
      localStorage.setItem(ACTIVE_INTERVIEW_KEY, sess.id);

      if (sess.status === "IN_PROGRESS") {
        try {
          const curQ = await apiFetch<CandidateQuestion | null>(
            `/api/v1/interviews/sessions/${sessionId}/current-question`
          );
          setActiveQuestion(curQ);
        } catch {
          setActiveQuestion(null);
        }
      } else {
        setActiveQuestion(null);
      }

      if (sess.status === "COMPLETED") {
        try {
          const rep = await apiFetch<InterviewReport>(
            `/api/v1/interviews/sessions/${sessionId}/report?candidate_session_id=${encodeURIComponent(
              candidateSessionId
            )}`
          );
          setReport(rep);
        } catch {
          setReport(null);
        }
      } else {
        setReport(null);
      }

      try {
        const evals = await apiFetch<EvaluationItem[]>(`/api/v1/evaluations/sessions/${sessionId}`);
        setEvaluations(evals);
      } catch {
        setEvaluations([]);
      }
    } catch (err) {
      localStorage.removeItem(ACTIVE_INTERVIEW_KEY);
      setActiveSession(null);
      setError(err instanceof Error ? err.message : "Failed to load interview session.");
    }
  };

  useEffect(() => {
    Promise.all([
      apiFetch<ResumeSummary[]>("/api/v1/resumes?limit=25"),
      apiFetch<JDSummary[]>("/api/v1/jds?limit=25"),
      apiFetch<InterviewSession[]>(
        `/api/v1/interviews/sessions?candidate_session_id=${encodeURIComponent(
          candidateSessionId
        )}&limit=10`
      ),
    ])
      .then(([resList, jdList, sessList]) => {
        const readyRes = resList.filter((r) => r.processing_status === "completed");
        setResumes(readyRes);
        if (readyRes.length > 0) setResumeId(readyRes[0].id);
        setJds(jdList.filter((j) => j.processing_status === "completed"));
        setRecentSessions(sessList);

        const savedId = localStorage.getItem(ACTIVE_INTERVIEW_KEY);
        if (savedId) {
          loadSessionState(savedId);
        }
      })
      .catch((err: Error) => setError(err.message));
  }, [candidateSessionId]);

  const handleStartNew = async () => {
    if (!resumeId) {
      setError("Upload and analyze a resume first in Resume Intelligence.");
      return;
    }
    if (!targetRole.trim()) {
      setError("Target role is required.");
      return;
    }
    setStarting(true);
    setError(null);
    try {
      const qset = await apiFetch<{ id: string }>("/api/v1/questions/generate", {
        method: "POST",
        body: JSON.stringify({
          resume_id: resumeId,
          jd_analysis_id: jdId || null,
          target_role: targetRole.trim(),
          category,
          difficulty,
          question_count: Number(questionCount),
          duration_minutes: Number(durationMinutes),
          session_id: candidateSessionId,
          candidate_session_id: candidateSessionId,
        }),
      });

      const created = await apiFetch<InterviewSession>("/api/v1/interviews/sessions", {
        method: "POST",
        body: JSON.stringify({
          question_set_id: qset.id,
          communication_mode: commMode,
          feedback_mode: feedbackMode,
          enable_followups: enableFollowups,
          candidate_session_id: candidateSessionId,
        }),
      });

      await apiFetch<InterviewTurnResponse>(`/api/v1/interviews/sessions/${created.id}/start`, {
        method: "POST",
      });
      await loadSessionState(created.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start interview.");
    } finally {
      setStarting(false);
    }
  };

  const handleSubmitAnswer = async (answerText: string) => {
    if (!activeSession || !activeQuestion) return;
    setSubmitting(true);
    setError(null);
    try {
      await apiFetch<InterviewTurnResponse>(
        `/api/v1/interviews/sessions/${activeSession.id}/answer`,
        {
          method: "POST",
          body: JSON.stringify({
            question_id: activeQuestion.id,
            answer_text: answerText,
            input_source: "text",
          }),
        }
      );
      await loadSessionState(activeSession.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to submit answer.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleControl = async (action: "pause" | "resume" | "end") => {
    if (!activeSession) return;
    setSubmitting(true);
    setError(null);
    try {
      await apiFetch(`/api/v1/interviews/sessions/${activeSession.id}/${action}`, {
        method: "POST",
        ...(action === "end" ? { body: JSON.stringify({ cancel: false }) } : {}),
      });
      await loadSessionState(activeSession.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : `Failed to ${action} interview.`);
    } finally {
      setSubmitting(false);
    }
  };

  const handleCloseActiveView = () => {
    localStorage.removeItem(ACTIVE_INTERVIEW_KEY);
    setActiveSession(null);
    setMessages([]);
    setActiveQuestion(null);
    setReport(null);
  };

  if (activeSession) {
    return (
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <p className="text-sm text-[#64748B]">
            Active Session: <span className="font-mono text-xs">{activeSession.id}</span>
          </p>
          <Button variant="outline" size="sm" onClick={handleCloseActiveView}>
            <RotateCcw className="h-3.5 w-3.5" />
            Configure New Interview
          </Button>
        </div>

        {error && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
            {error}
          </div>
        )}

        {activeSession.communication_mode === "text" ? (
          <TextInterviewPanel
            session={activeSession}
            messages={messages}
            activeQuestion={activeQuestion}
            progress={progress}
            evaluations={evaluations}
            report={report}
            feedbackMode={feedbackMode}
            submitting={submitting}
            onSubmitAnswer={handleSubmitAnswer}
            onPause={() => handleControl("pause")}
            onResume={() => handleControl("resume")}
            onEnd={() => handleControl("end")}
          />
        ) : activeSession.communication_mode === "voice" ? (
          <VoiceInterviewPanel
            session={activeSession}
            messages={messages}
            activeQuestion={activeQuestion}
            progress={progress}
            report={report}
            onRefreshSession={() => loadSessionState(activeSession.id)}
            onPause={() => handleControl("pause")}
            onResume={() => handleControl("resume")}
            onEnd={() => handleControl("end")}
          />
        ) : (
          <VideoInterviewPanel
            session={activeSession}
            activeQuestion={activeQuestion}
            progress={progress}
            report={report}
            onRefreshSession={() => loadSessionState(activeSession.id)}
            onEnd={() => handleControl("end")}
          />
        )}
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="inline-flex rounded-xl border border-[#E2E8F0] bg-white p-1">
        <button
          type="button"
          onClick={() => setInterviewScope("single")}
          className={`rounded-lg px-4 py-2 text-sm font-medium transition-colors cursor-pointer ${
            interviewScope === "single"
              ? "bg-[#111827] text-white"
              : "text-[#64748B] hover:text-[#0F172A]"
          }`}
        >
          Individual Interview
        </button>
        <button
          type="button"
          onClick={() => setInterviewScope("hiring_drive")}
          className={`rounded-lg px-4 py-2 text-sm font-medium transition-colors cursor-pointer ${
            interviewScope === "hiring_drive"
              ? "bg-[#6366F1] text-white"
              : "text-[#64748B] hover:text-[#0F172A]"
          }`}
        >
          5-Round Hiring Simulation
        </button>
      </div>

      {interviewScope === "hiring_drive" ? (
        <HiringDriveSection
          resumes={resumes}
          jds={jds}
          onLaunchSession={loadSessionState}
        />
      ) : (
        <>
          <Card>
        <CardHeader>
          <CardTitle>Configure AI Interview</CardTitle>
          <CardDescription>
            Select your resume, optional JD, role, difficulty, and preferred communication mode.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-[#64748B]">Saved Resume</label>
              <select
                value={resumeId}
                onChange={(e) => setResumeId(e.target.value)}
                className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm"
              >
                {resumes.length === 0 && <option value="">No analyzed resume found</option>}
                {resumes.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.original_filename}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[#64748B]">
                Job Description (Optional)
              </label>
              <select
                value={jdId}
                onChange={(e) => setJdId(e.target.value)}
                className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm"
              >
                <option value="">None (Resume-Only Interview)</option>
                {jds.map((j) => (
                  <option key={j.id} value={j.id}>
                    {j.company_name} — {j.job_title}
                  </option>
                ))}
              </select>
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
              <label className="mb-1 block text-xs font-medium text-[#64748B]">Category</label>
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm"
              >
                {CATEGORIES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-[#64748B]">Difficulty</label>
              <select
                value={difficulty}
                onChange={(e) => setDifficulty(e.target.value)}
                className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm"
              >
                {DIFFICULTIES.map((d) => (
                  <option key={d} value={d}>
                    {d}
                  </option>
                ))}
              </select>
            </div>

            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="mb-1 block text-xs font-medium text-[#64748B]">Questions</label>
                <input
                  type="number"
                  min={1}
                  max={10}
                  value={questionCount}
                  onChange={(e) => setQuestionCount(Number(e.target.value))}
                  className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#64748B]">Duration (min)</label>
                <input
                  type="number"
                  min={5}
                  max={90}
                  value={durationMinutes}
                  onChange={(e) => setDurationMinutes(Number(e.target.value))}
                  className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm"
                />
              </div>
            </div>
          </div>

          <div>
            <label className="mb-2 block text-xs font-medium text-[#64748B]">Interview Mode</label>
            <div className="grid gap-3 sm:grid-cols-3">
              {[
                { id: "text" as const, label: "Text Interview", desc: "Chat-style Q&A", icon: MessageSquare },
                { id: "voice" as const, label: "Voice Interview", desc: "Voice conversation with AI", icon: Mic },
                { id: "video" as const, label: "Video Interview", desc: "Live camera & AI interviewer", icon: Video },
              ].map((m) => {
                const Icon = m.icon;
                const active = commMode === m.id;
                return (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => setCommMode(m.id)}
                    className={`flex items-start gap-3 rounded-xl border p-3.5 text-left transition-colors cursor-pointer ${
                      active
                        ? "border-[#6366F1] bg-indigo-50/60"
                        : "border-[#E2E8F0] bg-white hover:bg-[#F8FAFC]"
                    }`}
                  >
                    <Icon className={`mt-0.5 h-4 w-4 ${active ? "text-[#6366F1]" : "text-[#64748B]"}`} />
                    <div>
                      <p className="text-sm font-medium text-[#0F172A]">{m.label}</p>
                      <p className="text-xs text-[#64748B]">{m.desc}</p>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-4 border-t border-[#E2E8F0] pt-4">
            <div className="flex flex-wrap items-center gap-4 text-xs text-[#0F172A]">
              <label className="flex items-center gap-1.5">
                <input
                  type="radio"
                  checked={feedbackMode === "simulation"}
                  onChange={() => setFeedbackMode("simulation")}
                />
                Simulation (Report at End)
              </label>
              <label className="flex items-center gap-1.5">
                <input
                  type="radio"
                  checked={feedbackMode === "practice"}
                  onChange={() => setFeedbackMode("practice")}
                />
                Practice (Feedback After Each Answer)
              </label>
              <label className="flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={enableFollowups}
                  onChange={(e) => setEnableFollowups(e.target.checked)}
                />
                Contextual Follow-Ups
              </label>
            </div>

            <Button variant="primary" onClick={handleStartNew} disabled={starting}>
              {starting ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  Generating Questions...
                </>
              ) : (
                <>
                  <Play className="h-4 w-4" />
                  Start Interview
                </>
              )}
            </Button>
          </div>

          {error && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
              {error}
            </div>
          )}
        </CardContent>
      </Card>

      {recentSessions.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <Layers className="h-4 w-4 text-[#6366F1]" />
              Resume Recent Interview
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-2">
            {recentSessions.slice(0, 5).map((s) => (
              <div
                key={s.id}
                className="flex items-center justify-between rounded-lg border border-[#E2E8F0] p-3 text-sm"
              >
                <div>
                  <p className="font-medium text-[#0F172A]">{s.target_role}</p>
                  <p className="text-xs text-[#64748B]">
                    {s.category} · {s.difficulty} · {s.communication_mode.toUpperCase()}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <Badge variant={s.status === "COMPLETED" ? "success" : "indigo"}>{s.status}</Badge>
                  <Button variant="outline" size="sm" onClick={() => loadSessionState(s.id)}>
                    Open
                  </Button>
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      )}
        </>
      )}
    </div>
  );
}
