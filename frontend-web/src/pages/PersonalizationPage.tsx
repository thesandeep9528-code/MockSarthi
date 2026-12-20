import { useEffect, useState } from "react";
import { Brain, RefreshCw, Sparkles } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { apiFetch, getCandidateSessionId } from "@/lib/api";

interface MemoryItem {
  id: string;
  memory_category: string;
  title: string;
  content: string;
  occurrence_count: number;
}

interface ProfileResp {
  target_role: string | null;
  has_sufficient_history: boolean;
  strongest_topics: string[];
  weakest_topics: string[];
  improving_topics: string[];
  topics_requiring_reassessment: string[];
  memories: MemoryItem[];
  interview_suggestions: {
    recommended_interview_type: string;
    recommended_difficulty: string;
    recommended_categories: string[];
    rationale: string;
  };
}

interface RecItem {
  topic: string;
  reason: string;
  priority: string;
  recommended_activity: string;
  suggested_difficulty: string;
  estimated_practice_minutes: number;
}

interface RetentionItem {
  topic_key: string;
  topic_name: string;
  category: string;
  retention_status: string;
  latest_score?: number | null;
  attempt_count: number;
}

export function PersonalizationPage() {
  const candidateSessionId = getCandidateSessionId();
  const [profile, setProfile] = useState<ProfileResp | null>(null);
  const [recs, setRecs] = useState<RecItem[]>([]);
  const [topics, setTopics] = useState<RetentionItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAll = async (refresh = false) => {
    setLoading(true);
    setError(null);
    const q = `candidate_session_id=${encodeURIComponent(candidateSessionId)}`;
    try {
      if (refresh) {
        await apiFetch(`/api/v1/personalization/profile/refresh?${q}`, { method: "POST" });
      }
      const [prof, recList, lh] = await Promise.all([
        apiFetch<ProfileResp>(`/api/v1/personalization/profile?${q}`),
        apiFetch<RecItem[]>(`/api/v1/personalization/recommendations?${q}`),
        apiFetch<{ topics: RetentionItem[] }>(`/api/v1/personalization/learning-history?${q}`),
      ]);
      setProfile(prof);
      setRecs(recList);
      setTopics(lh.topics || []);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load personalization data.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, [candidateSessionId]);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-lg font-semibold text-[#0F172A]">AI Personalization & Memory</h2>
          <p className="text-xs text-[#64748B]">
            Cross-session strengths, weaknesses, retention tracking, and tailored next-practice priorities.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => loadAll(true)} disabled={loading}>
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh Profile
        </Button>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
          {error}
        </div>
      )}

      {profile && (
        <div className="grid gap-6 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <Sparkles className="h-4 w-4 text-[#6366F1]" />
                Next Interview Suggestion
              </CardTitle>
              <CardDescription>
                Target Role: {profile.target_role || "Software Developer"}
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-2 text-xs">
              <p>
                <strong>Recommended Type:</strong>{" "}
                {profile.interview_suggestions.recommended_interview_type}
              </p>
              <p>
                <strong>Difficulty:</strong> {profile.interview_suggestions.recommended_difficulty}
              </p>
              <p>
                <strong>Categories:</strong>{" "}
                {profile.interview_suggestions.recommended_categories.join(", ")}
              </p>
              <p className="text-[#64748B]">{profile.interview_suggestions.rationale}</p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <Brain className="h-4 w-4 text-[#14B8A6]" />
                Knowledge Retention & Reassessment
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 text-xs">
              {topics.length === 0 ? (
                <p className="text-[#64748B]">No topic retention history recorded yet.</p>
              ) : (
                topics.slice(0, 6).map((t) => (
                  <div
                    key={t.topic_key}
                    className="flex items-center justify-between rounded-lg border border-[#E2E8F0] p-2.5"
                  >
                    <div>
                      <p className="font-medium text-[#0F172A]">
                        {t.topic_name} ({t.category})
                      </p>
                      <p className="text-[#64748B]">
                        {t.attempt_count} attempt(s)
                        {t.latest_score != null ? ` · Latest: ${t.latest_score.toFixed(1)}/100` : ""}
                      </p>
                    </div>
                    <Badge
                      variant={
                        t.retention_status === "Needs Reassessment"
                          ? "warning"
                          : t.retention_status === "Improving"
                          ? "teal"
                          : t.retention_status === "Consistent"
                          ? "success"
                          : "neutral"
                      }
                    >
                      {t.retention_status}
                    </Badge>
                  </div>
                ))
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Recommended Next Practice</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2.5 text-xs">
              {recs.length === 0 ? (
                <p className="text-[#64748B]">Complete an interview or upload a JD to generate recommendations.</p>
              ) : (
                recs.map((r) => (
                  <div key={r.topic} className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-[#0F172A]">{r.topic}</span>
                      <Badge variant={r.priority === "High" ? "danger" : "indigo"}>{r.priority}</Badge>
                    </div>
                    <p className="mt-1 text-[#64748B]">{r.reason}</p>
                    <p className="mt-1 text-[#0F172A]">
                      {r.recommended_activity} · {r.suggested_difficulty} (~{r.estimated_practice_minutes}m)
                    </p>
                  </div>
                ))
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Persistent Candidate Memory ({profile.memories.length})</CardTitle>
            </CardHeader>
            <CardContent className="max-h-80 space-y-2 overflow-y-auto text-xs">
              {profile.memories.length === 0 ? (
                <p className="text-[#64748B]">No memory entries stored yet.</p>
              ) : (
                profile.memories.map((m) => (
                  <div key={m.id} className="rounded-lg border border-[#E2E8F0] p-2.5">
                    <div className="flex items-center justify-between">
                      <span className="font-medium text-[#0F172A]">{m.title}</span>
                      <Badge variant="neutral">{m.memory_category}</Badge>
                    </div>
                    <p className="mt-1 text-[#64748B]">{m.content}</p>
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
