import { useEffect, useState } from "react";
import { CalendarCheck2, Loader2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { apiFetch, getCandidateSessionId } from "@/lib/api";

interface PlanTask {
  id: string;
  priority_rank: number;
  topic: string;
  activity_type: string;
  reason: string;
  difficulty: string;
  estimated_minutes: number;
  completion_status: "Pending" | "In Progress" | "Completed";
}

interface PrepPlan {
  id: string;
  target_role: string;
  daily_minutes: number;
  preferred_duration_minutes: number;
  preparation_focus: string;
  total_planned_minutes: number;
  tasks: PlanTask[];
}

export function PlannerPage() {
  const candidateSessionId = getCandidateSessionId();
  const [targetRole, setTargetRole] = useState("Software Developer");
  const [dailyMinutes, setDailyMinutes] = useState(45);
  const [prefDuration, setPrefDuration] = useState(20);
  const [focus, setFocus] = useState("Weaknesses & Role Readiness");
  const [plan, setPlan] = useState<PrepPlan | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadPlan = async () => {
    try {
      const p = await apiFetch<PrepPlan | null>(
        `/api/v1/personalization/plan?candidate_session_id=${encodeURIComponent(candidateSessionId)}`
      );
      setPlan(p);
      if (p?.target_role) setTargetRole(p.target_role);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load preparation plan.");
    }
  };

  useEffect(() => {
    loadPlan();
  }, [candidateSessionId]);

  const handleGenerate = async () => {
    setBusy(true);
    setError(null);
    try {
      const created = await apiFetch<PrepPlan>("/api/v1/personalization/plan", {
        method: "POST",
        body: JSON.stringify({
          candidate_session_id: candidateSessionId,
          target_role: targetRole.trim() || "Software Developer",
          daily_minutes: Number(dailyMinutes),
          preferred_duration_minutes: Number(prefDuration),
          preparation_focus: focus.trim() || "Balanced",
        }),
      });
      setPlan(created);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate daily plan.");
    } finally {
      setBusy(false);
    }
  };

  const handleStatusChange = async (
    taskId: string,
    status: "Pending" | "In Progress" | "Completed"
  ) => {
    try {
      const updated = await apiFetch<PlanTask>(`/api/v1/personalization/plan/tasks/${taskId}`, {
        method: "PATCH",
        body: JSON.stringify({
          candidate_session_id: candidateSessionId,
          completion_status: status,
        }),
      });
      setPlan((prev) =>
        prev
          ? {
              ...prev,
              tasks: prev.tasks.map((t) => (t.id === taskId ? updated : t)),
            }
          : prev
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update task.");
    }
  };

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>Configure Daily Preparation Plan</CardTitle>
          <CardDescription>
            Deterministic planner that prioritizes weaknesses and JD gaps within your available time.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-4">
            <div>
              <label className="mb-1 block text-xs font-medium text-[#64748B]">Target Role</label>
              <input
                value={targetRole}
                onChange={(e) => setTargetRole(e.target.value)}
                className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[#64748B]">Daily Minutes</label>
              <input
                type="number"
                min={15}
                max={240}
                value={dailyMinutes}
                onChange={(e) => setDailyMinutes(Number(e.target.value))}
                className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[#64748B]">Session Length (m)</label>
              <input
                type="number"
                min={10}
                max={90}
                value={prefDuration}
                onChange={(e) => setPrefDuration(Number(e.target.value))}
                className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[#64748B]">Focus</label>
              <input
                value={focus}
                onChange={(e) => setFocus(e.target.value)}
                className="w-full rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm"
              />
            </div>
          </div>

          <Button variant="primary" onClick={handleGenerate} disabled={busy}>
            {busy ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Planning...
              </>
            ) : (
              <>
                <CalendarCheck2 className="h-4 w-4" />
                Generate / Update Daily Plan
              </>
            )}
          </Button>
          {error && <p className="text-xs text-red-600">{error}</p>}
        </CardContent>
      </Card>

      {plan && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">
              Today&apos;s Tasks ({plan.total_planned_minutes}/{plan.daily_minutes} mins)
            </CardTitle>
            <CardDescription>
              Role: {plan.target_role} · Focus: {plan.preparation_focus}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {plan.tasks.map((t) => (
              <div
                key={t.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#E2E8F0] bg-[#F8FAFC] p-4"
              >
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-semibold text-[#0F172A]">{t.topic}</span>
                    <Badge variant="indigo">{t.difficulty}</Badge>
                    <Badge variant="neutral">{t.estimated_minutes}m</Badge>
                  </div>
                  <p className="text-xs text-[#64748B]">
                    {t.activity_type} — {t.reason}
                  </p>
                </div>

                <select
                  value={t.completion_status}
                  onChange={(e) =>
                    handleStatusChange(
                      t.id,
                      e.target.value as "Pending" | "In Progress" | "Completed"
                    )
                  }
                  className="rounded-lg border border-[#E2E8F0] bg-white px-3 py-1.5 text-xs font-medium"
                >
                  <option value="Pending">Pending</option>
                  <option value="In Progress">In Progress</option>
                  <option value="Completed">Completed</option>
                </select>
              </div>
            ))}
          </CardContent>
        </Card>
      )}
    </div>
  );
}
