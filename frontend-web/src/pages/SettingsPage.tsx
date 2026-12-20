import { useState } from "react";
import { useOutletContext } from "react-router-dom";
import { Save } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { getCandidateSessionId, setCandidateSessionId, type HealthResponse } from "@/lib/api";

interface OutletCtx {
  health: HealthResponse | null;
  healthError: string | null;
}

export function SettingsPage() {
  const { health, healthError } = useOutletContext<OutletCtx>();
  const [sessionInput, setSessionInput] = useState(getCandidateSessionId());
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  const handleSave = () => {
    const updated = setCandidateSessionId(sessionInput);
    setSessionInput(updated);
    setSavedMsg(`Candidate session ID updated to '${updated}'. Reloading data...`);
    window.setTimeout(() => window.location.reload(), 400);
  };

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>Candidate Session Identity</CardTitle>
          <CardDescription>
            Isolates your interview sessions, recordings, analytics, and personalization memory in PostgreSQL.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="flex flex-col gap-3 sm:flex-row sm:items-center">
            <input
              value={sessionInput}
              onChange={(e) => setSessionInput(e.target.value)}
              className="w-full max-w-md rounded-lg border border-[#E2E8F0] bg-white px-3 py-2 text-sm"
            />
            <Button variant="primary" onClick={handleSave}>
              <Save className="h-4 w-4" />
              Save Session ID
            </Button>
          </div>
          {savedMsg && <p className="text-xs text-emerald-700">{savedMsg}</p>}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Backend & Database Diagnostics</CardTitle>
        </CardHeader>
        <CardContent className="space-y-2 text-sm">
          {healthError ? (
            <Badge variant="danger">Backend Unreachable: {healthError}</Badge>
          ) : health ? (
            <div className="flex flex-wrap gap-2">
              <Badge variant="success">API: {health.status}</Badge>
              <Badge variant={health.database.connected ? "teal" : "danger"}>
                PostgreSQL: {health.database.connected ? "Connected" : "Disconnected"}
              </Badge>
              <Badge variant="neutral">Env: {health.environment}</Badge>
            </div>
          ) : (
            <p className="text-xs text-[#64748B]">Checking...</p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
