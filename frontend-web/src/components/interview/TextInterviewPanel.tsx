import { useState } from "react";
import { CheckCircle2, Clock, Loader2, Pause, Play, Send, Square } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type {
  CandidateQuestion,
  EvaluationItem,
  FeedbackMode,
  InterviewMessage,
  InterviewProgress,
  InterviewReport,
  InterviewSession,
} from "@/types/interview";

interface TextInterviewPanelProps {
  session: InterviewSession;
  messages: InterviewMessage[];
  activeQuestion: CandidateQuestion | null;
  progress: InterviewProgress | null;
  evaluations: EvaluationItem[];
  report: InterviewReport | null;
  feedbackMode: FeedbackMode;
  submitting: boolean;
  onSubmitAnswer: (answerText: string) => Promise<void>;
  onPause: () => Promise<void>;
  onResume: () => Promise<void>;
  onEnd: () => Promise<void>;
}

function formatSeconds(sec: number): string {
  const m = Math.floor(sec / 60);
  const s = sec % 60;
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

export function TextInterviewPanel({
  session,
  messages,
  activeQuestion,
  progress,
  evaluations,
  report,
  feedbackMode,
  submitting,
  onSubmitAnswer,
  onPause,
  onResume,
  onEnd,
}: TextInterviewPanelProps) {
  const [answerText, setAnswerText] = useState("");

  const handleSend = async () => {
    const trimmed = answerText.trim();
    if (!trimmed || submitting) return;
    await onSubmitAnswer(trimmed);
    setAnswerText("");
  };

  return (
    <div className="space-y-5">
      <Card>
        <CardContent className="flex flex-wrap items-center justify-between gap-3 p-4">
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="indigo">{session.target_role}</Badge>
            <Badge variant="neutral">{session.category}</Badge>
            <Badge variant="teal">
              Difficulty: {activeQuestion?.difficulty || session.difficulty}
            </Badge>
            <Badge
              variant={
                session.status === "IN_PROGRESS"
                  ? "success"
                  : session.status === "PAUSED"
                  ? "warning"
                  : "neutral"
              }
            >
              {session.status}
            </Badge>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {progress && (
              <div className="flex items-center gap-3 text-xs text-[#64748B]">
                <span>
                  Q {progress.current_question_position}/{progress.total_questions}
                </span>
                <span className="inline-flex items-center gap-1 font-mono font-medium text-[#0F172A]">
                  <Clock className="h-3.5 w-3.5 text-[#6366F1]" />
                  {formatSeconds(progress.remaining_seconds)}
                </span>
              </div>
            )}

            {session.status === "IN_PROGRESS" && (
              <Button variant="outline" size="sm" onClick={onPause} disabled={submitting}>
                <Pause className="h-3.5 w-3.5" />
                Pause
              </Button>
            )}
            {session.status === "PAUSED" && (
              <Button variant="primary" size="sm" onClick={onResume} disabled={submitting}>
                <Play className="h-3.5 w-3.5" />
                Resume
              </Button>
            )}
            {(session.status === "IN_PROGRESS" || session.status === "PAUSED") && (
              <Button variant="destructive" size="sm" onClick={onEnd} disabled={submitting}>
                <Square className="h-3.5 w-3.5" />
                End
              </Button>
            )}
          </div>
        </CardContent>
      </Card>

      {activeQuestion && session.status === "IN_PROGRESS" && (
        <Card className="border-indigo-200 bg-indigo-50/40">
          <CardHeader className="pb-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <CardTitle className="text-sm text-[#111827]">
                {activeQuestion.is_followup
                  ? `Follow-Up Question (${activeQuestion.followup_type || "Probe"})`
                  : `Question ${activeQuestion.order_index}`}
              </CardTitle>
              <div className="flex gap-1.5">
                <Badge variant="indigo">{activeQuestion.subcategory}</Badge>
                <Badge variant="neutral">{activeQuestion.difficulty}</Badge>
              </div>
            </div>
          </CardHeader>
          <CardContent className="space-y-3 text-sm text-[#0F172A]">
            <p className="font-medium leading-relaxed">{activeQuestion.question_text}</p>

            {activeQuestion.coding_spec && (
              <div className="space-y-2 rounded-lg border border-[#E2E8F0] bg-white p-3 text-xs">
                <p className="font-semibold text-[#111827]">Coding Specification</p>
                <p>{activeQuestion.coding_spec.problem_statement}</p>
                <p className="text-[#64748B]">
                  <strong>Input/Output:</strong> {activeQuestion.coding_spec.input_output_spec}
                </p>
                {activeQuestion.coding_spec.constraints.length > 0 && (
                  <p className="text-[#64748B]">
                    <strong>Constraints:</strong> {activeQuestion.coding_spec.constraints.join(" · ")}
                  </p>
                )}
              </div>
            )}
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader className="pb-2">
          <CardTitle className="text-sm">Interview Conversation</CardTitle>
          <CardDescription>
            {feedbackMode === "simulation"
              ? "Simulation Mode: detailed scores and feedback appear after completion."
              : "Practice Mode: evaluation feedback appears below after each answer."}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="max-h-[420px] space-y-3 overflow-y-auto rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-4">
            {messages.length === 0 ? (
              <p className="text-xs text-[#64748B]">No messages yet.</p>
            ) : (
              messages.map((msg) => {
                const isCandidate = msg.role === "candidate";
                return (
                  <div
                    key={msg.id}
                    className={`flex ${isCandidate ? "justify-end" : "justify-start"}`}
                  >
                    <div
                      className={`max-w-[82%] rounded-xl px-3.5 py-2.5 text-sm leading-relaxed ${
                        isCandidate
                          ? "bg-[#111827] text-white"
                          : "border border-[#E2E8F0] bg-white text-[#0F172A]"
                      }`}
                    >
                      <p className="mb-1 text-[10px] font-semibold uppercase tracking-wide opacity-70">
                        {isCandidate ? "You" : "MockSarthi AI"}
                      </p>
                      <p className="whitespace-pre-wrap">{msg.content}</p>
                    </div>
                  </div>
                );
              })
            )}
          </div>

          {session.status === "IN_PROGRESS" && activeQuestion && (
            <div className="space-y-2">
              <textarea
                rows={4}
                value={answerText}
                onChange={(e) => setAnswerText(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
                    e.preventDefault();
                    handleSend();
                  }
                }}
                placeholder="Type your answer here... (Ctrl+Enter to submit)"
                className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2.5 text-sm text-[#0F172A] focus:border-[#6366F1] focus:outline-none"
              />
              <div className="flex items-center justify-between">
                <span className="text-xs text-[#64748B]">
                  {answerText.length} characters
                </span>
                <Button
                  variant="primary"
                  onClick={handleSend}
                  disabled={!answerText.trim() || submitting}
                >
                  {submitting ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" />
                      Evaluating & Generating Next Turn...
                    </>
                  ) : (
                    <>
                      <Send className="h-4 w-4" />
                      Submit Answer
                    </>
                  )}
                </Button>
              </div>
            </div>
          )}

          {session.status === "PAUSED" && (
            <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-800">
              Interview is paused. Click <strong>Resume</strong> above to continue.
            </div>
          )}
        </CardContent>
      </Card>

      {feedbackMode === "practice" && evaluations.length > 0 && (
        <Card>
          <CardHeader>
            <CardTitle className="text-sm">Practice Mode — Answer Evaluations</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            {evaluations.map((ev, idx) => (
              <div key={ev.id} className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-[#0F172A]">Answer #{idx + 1}</span>
                  <Badge variant={ev.overall_score != null && ev.overall_score >= 70 ? "success" : "indigo"}>
                    Score: {ev.overall_score != null ? `${ev.overall_score.toFixed(1)}/100` : "N/A"}
                  </Badge>
                </div>
                {ev.feedback?.short_summary && (
                  <p className="mt-1.5 text-[#64748B]">{ev.feedback.short_summary}</p>
                )}
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      {session.status === "COMPLETED" && report && (
        <Card className="border-emerald-200">
          <CardHeader>
            <div className="flex items-center justify-between">
              <CardTitle className="flex items-center gap-2 text-base">
                <CheckCircle2 className="h-5 w-5 text-emerald-600" />
                Final Interview Report
              </CardTitle>
              <Badge variant="success">
                Overall: {report.overall_score != null ? `${report.overall_score.toFixed(1)}/100` : "N/A"}
              </Badge>
            </div>
            {report.evaluation_summary && (
              <CardDescription>{report.evaluation_summary}</CardDescription>
            )}
          </CardHeader>
          <CardContent className="space-y-4 text-xs">
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <p className="mb-1 font-semibold text-[#0F172A]">Strengths</p>
                <ul className="list-disc space-y-1 pl-4 text-[#64748B]">
                  {(report.strengths || []).map((s, i) => (
                    <li key={i}>{s}</li>
                  ))}
                </ul>
              </div>
              <div>
                <p className="mb-1 font-semibold text-[#0F172A]">Improvement Areas</p>
                <ul className="list-disc space-y-1 pl-4 text-[#64748B]">
                  {(report.improvement_areas || []).map((a, i) => (
                    <li key={i}>{a}</li>
                  ))}
                </ul>
              </div>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
