import { useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { apiFetch, getCandidateSessionId } from "@/lib/api";

interface AnalyticsOverview {
  completed_interviews: number;
  evaluated_answers: number;
  overall_average_score: number | null;
  overall_trend: string;
  strongest_category: string | null;
  weakest_category: string | null;
  readiness?: {
    overall_label: string;
    overall_score: number | null;
    indicators: Array<{
      domain: string;
      label: string;
      score: number | null;
      evidence_summary: string;
    }>;
  };
}

interface CategoryItem {
  category: string;
  average_score: number;
  evaluated_count: number;
}

interface MistakeItem {
  pattern_label: string;
  occurrences: number;
  severity: string;
  trend: string;
}

export function AnalyticsPage() {
  const candidateSessionId = getCandidateSessionId();
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [categories, setCategories] = useState<CategoryItem[]>([]);
  const [mistakes, setMistakes] = useState<MistakeItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAll = async () => {
    setLoading(true);
    setError(null);
    try {
      const q = `candidate_session_id=${encodeURIComponent(candidateSessionId)}`;
      const [ov, cats, mist] = await Promise.all([
        apiFetch<AnalyticsOverview>(`/api/v1/analytics/overview?${q}`),
        apiFetch<CategoryItem[]>(`/api/v1/analytics/categories?${q}`),
        apiFetch<MistakeItem[]>(`/api/v1/analytics/mistakes?${q}`),
      ]);
      setOverview(ov);
      setCategories(cats);
      setMistakes(mist);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load analytics.");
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
          <h2 className="text-lg font-semibold text-[#0F172A]">Performance & Readiness</h2>
          <p className="text-xs text-[#64748B]">
            Calculated deterministically from reliable Phase 6 evaluations (failed/low-confidence excluded).
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={loadAll} disabled={loading}>
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
          Refresh
        </Button>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-sm text-red-700">
          {error}
        </div>
      )}

      {overview && (
        <>
          <div className="grid gap-4 sm:grid-cols-4">
            <Card>
              <CardHeader className="pb-2">
                <CardDescription>Completed Interviews</CardDescription>
                <CardTitle>{overview.completed_interviews}</CardTitle>
              </CardHeader>
            </Card>
            <Card>
              <CardHeader className="pb-2">
                <CardDescription>Evaluated Answers</CardDescription>
                <CardTitle>{overview.evaluated_answers}</CardTitle>
              </CardHeader>
            </Card>
            <Card>
              <CardHeader className="pb-2">
                <CardDescription>Average Score</CardDescription>
                <CardTitle>
                  {overview.overall_average_score != null
                    ? `${overview.overall_average_score.toFixed(1)}/100`
                    : "N/A"}
                </CardTitle>
              </CardHeader>
            </Card>
            <Card>
              <CardHeader className="pb-2">
                <CardDescription>Readiness</CardDescription>
                <CardTitle>{overview.readiness?.overall_label || "Insufficient Evidence"}</CardTitle>
              </CardHeader>
            </Card>
          </div>

          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Category-Wise Scores</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                {categories.length === 0 ? (
                  <p className="text-xs text-[#64748B]">Insufficient category evidence yet.</p>
                ) : (
                  categories.map((c) => (
                    <div key={c.category} className="space-y-1">
                      <div className="flex justify-between text-xs">
                        <span className="font-medium text-[#0F172A]">
                          {c.category} ({c.evaluated_count} answers)
                        </span>
                        <span className="font-semibold">{c.average_score.toFixed(1)}/100</span>
                      </div>
                      <div className="h-2 overflow-hidden rounded-full bg-slate-100">
                        <div
                          className="h-full rounded-full bg-[#6366F1]"
                          style={{ width: `${Math.min(100, c.average_score)}%` }}
                        />
                      </div>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="text-base">Repeated Mistake Patterns</CardTitle>
              </CardHeader>
              <CardContent className="space-y-2.5 text-xs">
                {mistakes.length === 0 ? (
                  <p className="text-[#64748B]">No recurring mistake patterns detected yet.</p>
                ) : (
                  mistakes.map((m, idx) => (
                    <div
                      key={idx}
                      className="flex items-center justify-between rounded-lg border border-[#E2E8F0] p-3"
                    >
                      <div>
                        <p className="font-medium text-[#0F172A]">{m.pattern_label}</p>
                        <p className="text-[#64748B]">
                          {m.occurrences} occurrences · Trend: {m.trend}
                        </p>
                      </div>
                      <Badge variant={m.severity === "high" ? "danger" : "warning"}>
                        {m.severity}
                      </Badge>
                    </div>
                  ))
                )}
              </CardContent>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
