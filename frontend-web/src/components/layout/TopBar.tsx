import { LogOut, Menu, Play, User } from "lucide-react";
import { useNavigate } from "react-router-dom";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  clearAuthSession,
  getAuthUser,
  getCandidateSessionId,
  type HealthResponse,
} from "@/lib/api";

interface TopBarProps {
  title: string;
  health: HealthResponse | null;
  healthError: string | null;
  onOpenMobileMenu: () => void;
}

export function TopBar({
  title,
  health,
  healthError,
  onOpenMobileMenu,
}: TopBarProps) {
  const navigate = useNavigate();
  const sessionId = getCandidateSessionId();
  const authUser = getAuthUser();

  const backendOk = Boolean(health && health.status === "ok");
  const dbOk = Boolean(health?.database?.connected);

  return (
    <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-[#E2E8F0] bg-white px-4 sm:px-6">
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          className="rounded-lg border border-[#E2E8F0] p-2 text-[#64748B] hover:bg-[#F8FAFC] hover:text-[#0F172A] lg:hidden"
          aria-label="Open navigation"
        >
          <Menu className="h-4 w-4" />
        </button>
        <div>
          <h1 className="text-base font-semibold text-[#0F172A] sm:text-lg">{title}</h1>
        </div>
      </div>

      <div className="flex items-center gap-2.5 sm:gap-3">
        <div className="hidden items-center gap-2 md:flex">
          {healthError ? (
            <Badge variant="danger">Backend Offline</Badge>
          ) : health ? (
            <>
              <Badge variant={backendOk ? "success" : "warning"}>
                API {backendOk ? "Connected" : "Degraded"}
              </Badge>
              <Badge variant={dbOk ? "teal" : "danger"}>
                PostgreSQL {dbOk ? "Connected" : "Disconnected"}
              </Badge>
            </>
          ) : (
            <Badge variant="neutral">Checking API...</Badge>
          )}
        </div>

        <Button
          variant="primary"
          size="sm"
          onClick={() => navigate("/interview")}
          className="hidden sm:inline-flex"
        >
          <Play className="h-3.5 w-3.5" />
          Start Interview
        </Button>

        <button
          type="button"
          onClick={() => navigate("/settings")}
          title={`Signed in: ${authUser?.email || sessionId}`}
          className="flex items-center gap-2 rounded-lg border border-[#E2E8F0] bg-[#F8FAFC] px-2.5 py-1.5 text-xs font-medium text-[#0F172A] hover:bg-slate-100"
        >
          <User className="h-3.5 w-3.5 text-[#6366F1]" />
          <span className="hidden max-w-[120px] truncate sm:inline">
            {authUser?.full_name || sessionId}
          </span>
        </button>

        <Button
          variant="ghost"
          size="icon"
          title="Sign Out"
          aria-label="Sign Out"
          onClick={() => {
            clearAuthSession();
            navigate("/login", { replace: true });
          }}
        >
          <LogOut className="h-4 w-4 text-[#64748B]" />
        </Button>
      </div>
    </header>
  );
}
