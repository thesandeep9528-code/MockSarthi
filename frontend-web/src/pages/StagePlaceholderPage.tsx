import { useOutletContext } from "react-router-dom";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { HealthResponse } from "@/lib/api";

interface AppOutletContext {
  health: HealthResponse | null;
  healthError: string | null;
}

interface StagePlaceholderPageProps {
  title: string;
  description: string;
  stageLabel: string;
}

export function StagePlaceholderPage({
  title,
  description,
  stageLabel,
}: StagePlaceholderPageProps) {
  const { health, healthError } = useOutletContext<AppOutletContext>();

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold text-[#0F172A]">{title}</h2>
          <p className="mt-1 text-sm text-[#64748B]">{description}</p>
        </div>
        <Badge variant="indigo">{stageLabel}</Badge>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Backend Connectivity</CardTitle>
          <CardDescription>
            Live status from the existing FastAPI + PostgreSQL backend (`/health`).
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-2 text-sm">
          {healthError ? (
            <p className="text-red-600">
              Unable to reach FastAPI backend: {healthError}
            </p>
          ) : health ? (
            <div className="grid gap-3 sm:grid-cols-3">
              <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                <p className="text-xs text-[#64748B]">Application</p>
                <p className="mt-1 font-medium text-[#0F172A]">
                  {health.app_name} ({health.environment})
                </p>
              </div>
              <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                <p className="text-xs text-[#64748B]">API Health</p>
                <p className="mt-1 font-medium text-emerald-700">{health.status}</p>
              </div>
              <div className="rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] p-3">
                <p className="text-xs text-[#64748B]">PostgreSQL</p>
                <p className="mt-1 font-medium text-[#0F172A]">
                  {health.database.connected ? "Connected" : "Disconnected"}
                </p>
              </div>
            </div>
          ) : (
            <p className="text-[#64748B]">Checking backend status...</p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
