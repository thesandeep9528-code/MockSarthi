import { useEffect, useState } from "react";
import { ArrowRight, Briefcase, CheckCircle2, FileText, Play, Sparkles } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { apiFetch, getCandidateSessionId } from "@/lib/api";

interface ResumeSummary {
  id: string;
  original_filename: string;
  page_count: number;
  processing_status: string;
  created_at: string;
}

interface InterviewSessionItem {
  id: string;
  target_role: string;
  category: string;
  difficulty: string;
  communication_mode: string;
  status: string;
  created_at: string;
}

interface AnalyticsOverview {
  completed_interviews: number;
  evaluated_answers: number;
  overall_average_score: number | null;
  strongest_category: string | null;
  weakest_category: string | null;
  readiness?: {
    overall_label: string;
    overall_score: number | null;
  };
}

interface PersonalizationProfile {
  target_role: string | null;
  strongest_topics: string[];
  weakest_topics: string[];
  improving_topics: string[];
  has_sufficient_history: boolean;
}

interface RecommendationItem {
  topic: string;
  reason: string;
  priority: string;
  recommended_activity: string;
  estimated_practice_minutes: number;
}

interface PrepPlan {
  total_planned_minutes: number;
  daily_minutes: number;
  tasks: Array<{
    id: string;
    topic: string;
    activity_type: string;
    estimated_minutes: number;
    completion_status: string;
  }>;
}

export function DashboardPage() {
  const navigate = useNavigate();
  const sessionId = getCandidateSessionId();

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [resumes, setResumes] = useState<ResumeSummary[]>([]);
  const [sessions, setSessions] = useState<InterviewSessionItem[]>([]);
  const [analytics, setAnalytics] = useState<AnalyticsOverview | null>(null);
  const [profile, setProfile] = useState<PersonalizationProfile | null>(null);
  const [recs, setRecs] = useState<RecommendationItem[]>([]);
  const [plan, setPlan] = useState<PrepPlan | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    Promise.all([
      apiFetch<ResumeSummary[]>("/api/v1/resumes?limit=10"),
      apiFetch<InterviewSessionItem[]>(
        `/api/v1/interviews/sessions?candidate_session_id=${encodeURIComponent(sessionId)}&limit=5`
      ),
      apiFetch<AnalyticsOverview>(
        `/api/v1/analytics/overview?candidate_session_id=${encodeURIComponent(sessionId)}`
      ),
      apiFetch<PersonalizationProfile>(
        `/api/v1/personalization/profile?candidate_session_id=${encodeURIComponent(sessionId)}`
      ),
      apiFetch<RecommendationItem[]>(
        `/api/v1/personalization/recommendations?candidate_session_id=${encodeURIComponent(sessionId)}`
      ),
      apiFetch<PrepPlan | null>(
        `/api/v1/personalization/plan?candidate_session_id=${encodeURIComponent(sessionId)}`
      ),
    ])
      .then(([resList, sessList, ov, prof, recList, prepPlan]) => {
        if (!active) return;
        setResumes(resList);
        setSessions(sessList);
        setAnalytics(ov);
        setProfile(prof);
        setRecs(recList);
        setPlan(prepPlan);
        setError(null);
      })
      .catch((err: Error) => {
        if (active) setError(err.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [sessionId]);

  const readyResumes = resumes.filter((r) => r.processing_status === "completed");
  const latestResume = readyResumes[0] ?? resumes[0] ?? null;

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-4 rounded-xl border border-[#E2E8F0] bg-white p-5 sm:flex-row sm:items-center">
        <div>
          <h2 className="text-xl font-semibold text-[#0F172A]">
            Welcome to MockSarthi
          </h2>
          <p className="mt-1 text-sm text-[#64748B]">
            Prepare with resume-grounded simulations, adaptive difficulty, and evidence-based feedback.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" size="sm" onClick={() => navigate("/resume")}>
            <FileText className="h-4 w-4" />
            Upload Resume
          </Button>
          <Button variant="outline" size="sm" onClick={() => navigate("/jd-analysis")}>
            <Briefcase className="h-4 w-4" />
            Analyze JD
          </Button>
          <Button variant="primary" size="sm" onClick={() => navigate("/interview")}>
            <Play className="h-4 w-4" />
            Start Interview
          </Button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          Failed to load dashboard data: {error}
        </div>
      )}

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Resume Status</CardDescription>
            <CardTitle className="text-base">
              {loading
                ? "Loading..."
                : latestResume
                ? latestResume.original_filename
                : "No Resume Uploaded"}
            </CardTitle>
          </CardHeader>
          <CardContent>
            {latestResume ? (
              <Badge variant={latestResume.processing_status === "completed" ? "success" : "warning"}>
                {latestResume.processing_status} ({latestResume.page_count}p)
              </Badge>
            ) : (
              <span className="text-xs text-[#64748B]">Upload a PDF to begin</span>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Target Role</CardDescription>
            <CardTitle className="text-base">
              {loading ? "Loading..." : profile?.target_role || "Not configured"}
            </CardTitle>
          </CardHeader>
          <CardContent>
            <span className="text-xs text-[#64748B]">
              {sessions.length > 0 ? "Synced from recent sessions" : "Set in interview setup"}
            </span>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Interview Readiness</CardDescription>
            <CardTitle className="text-base">
              {loading ? "Loading..." : analytics?.readiness?.overall_label || "Insufficient Evidence"}
            </CardTitle>
          </CardHeader>
          <CardContent>
            <span className="text-xs text-[#64748B]">
              {analytics?.readiness?.overall_score != null
                ? `Score: ${analytics.readiness.overall_score.toFixed(1)}/100`
                : "Complete 2+ interviews for readiness"}
            </span>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="pb-2">
            <CardDescription>Preparation Progress</CardDescription>
            <CardTitle className="text-base">
              {loading ? "Loading..." : `${analytics?.completed_interviews ?? 0} Completed`}
            </CardTitle>
          </CardHeader>
          <CardContent>
            <span className="text-xs text-[#64748B]">
              {analytics?.evaluated_answers ?? 0} evaluated answer(s)
              {analytics?.overall_average_score != null
                ? ` · Avg ${analytics.overall_average_score.toFixed(1)}/100`
                : ""}
            </span>
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Strengths & Improvement Areas</CardTitle>
            <CardDescription>Derived from your evaluated interview answers</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4 text-sm">
            <div>
              <p className="mb-1.5 text-xs font-medium uppercase tracking-wide text-[#64748B]">
                Strongest Topics
              </p>
              {profile?.strongest_topics?.length ? (
                <div className="flex flex-wrap gap-1.5">
                  {profile.strongest_topics.map((t) => (
                    <Badge key={t} variant="teal">
                      {t}
                    </Badge>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-[#64748B]">Insufficient evaluation evidence yet.</p>
              )}
            </div>

            <div>
              <p className="mb-1.5 text-xs font-medium uppercase tracking-wide text-[#64748B]">
                Focus / Weakest Areas
              </p>
              {profile?.weakest_topics?.length ? (
                <div className="flex flex-wrap gap-1.5">
                  {profile.weakest_topics.map((t) => (
                    <Badge key={t} variant="warning">
                      {t}
                    </Badge>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-[#64748B]">No weak areas flagged yet.</p>
              )}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Recommended Next Practice</CardTitle>
              <CardDescription>Prioritized from gaps, mistakes, and JD fit</CardDescription>
            </div>
            <Button variant="ghost" size="sm" onClick={() => navigate("/personalization")}>
              View All <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {recs.length > 0 ? (
              recs.slice(0, 3).map((rec) => (
                <div
                  key={rec.topic}
                  className="flex items-start justify-between gap-3 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <Sparkles className="h-3.5 w-3.5 shrink-0 text-[#6366F1]" />
                      <p className="truncate text-sm font-medium text-[#0F172A]">{rec.topic}</p>
                    </div>
                    <p className="mt-1 text-xs text-[#64748B]">{rec.reason}</p>
                  </div>
                  <Badge variant={rec.priority === "High" ? "danger" : "indigo"}>
                    {rec.priority}
                  </Badge>
                </div>
              ))
            ) : (
              <p className="text-xs text-[#64748B]">
                Complete a resume upload or mock interview to unlock tailored recommendations.
              </p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Recent Interview Activity</CardTitle>
              <CardDescription>Latest Text, Voice, and Video sessions</CardDescription>
            </div>
            <Button variant="ghost" size="sm" onClick={() => navigate("/history")}>
              History <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {sessions.length > 0 ? (
              sessions.map((s) => (
                <div
                  key={s.id}
                  className="flex items-center justify-between gap-3 rounded-lg border border-[#E2E8F0] p-3"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-[#0F172A]">{s.target_role}</p>
                    <p className="text-xs text-[#64748B]">
                      {s.category} · {s.difficulty} · {s.communication_mode.toUpperCase()}
                    </p>
                  </div>
                  <Badge
                    variant={
                      s.status === "COMPLETED"
                        ? "success"
                        : s.status === "IN_PROGRESS"
                        ? "indigo"
                        : "neutral"
                    }
                  >
                    {s.status}
                  </Badge>
                </div>
              ))
            ) : (
              <p className="text-xs text-[#64748B]">No interviews started yet.</p>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>Upcoming Preparation Tasks</CardTitle>
              <CardDescription>From your daily preparation plan</CardDescription>
            </div>
            <Button variant="ghost" size="sm" onClick={() => navigate("/planner")}>
              Planner <ArrowRight className="h-3.5 w-3.5" />
            </Button>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {plan?.tasks?.length ? (
              plan.tasks.slice(0, 4).map((t) => (
                <div
                  key={t.id}
                  className="flex items-center justify-between gap-3 rounded-lg border border-[#E2E8F0] p-3"
                >
                  <div className="flex min-w-0 items-center gap-2">
                    <CheckCircle2
                      className={`h-4 w-4 shrink-0 ${
                        t.completion_status === "Completed" ? "text-emerald-600" : "text-slate-400"
                      }`}
                    />
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-[#0F172A]">{t.topic}</p>
                      <p className="truncate text-xs text-[#64748B]">
                        {t.activity_type} · {t.estimated_minutes}m
                      </p>
                    </div>
                  </div>
                  <Badge variant={t.completion_status === "Completed" ? "success" : "neutral"}>
                    {t.completion_status}
                  </Badge>
                </div>
              ))
            ) : (
              <p className="text-xs text-[#64748B]">
                No daily plan created yet. Generate one in the Preparation Planner.
              </p>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
