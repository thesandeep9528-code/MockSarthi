import {
  BarChart3,
  Briefcase,
  CalendarCheck2,
  ChevronLeft,
  ChevronRight,
  FileText,
  History,
  LayoutDashboard,
  MessageSquareCode,
  Settings,
  Sparkles,
  X,
} from "lucide-react";
import { NavLink } from "react-router-dom";
import { cn } from "@/lib/utils";

export interface NavItem {
  label: string;
  path: string;
  icon: React.ComponentType<{ className?: string }>;
}

export const NAV_ITEMS: NavItem[] = [
  { label: "Dashboard", path: "/", icon: LayoutDashboard },
  { label: "Resume Intelligence", path: "/resume", icon: FileText },
  { label: "Job Description Analysis", path: "/jd-analysis", icon: Briefcase },
  { label: "AI Interview", path: "/interview", icon: MessageSquareCode },
  { label: "Interview History", path: "/history", icon: History },
  { label: "Performance Analytics", path: "/analytics", icon: BarChart3 },
  { label: "AI Personalization", path: "/personalization", icon: Sparkles },
  { label: "Preparation Planner", path: "/planner", icon: CalendarCheck2 },
  { label: "Settings", path: "/settings", icon: Settings },
];

interface SidebarProps {
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

export function Sidebar({
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
}: SidebarProps) {
  return (
    <>
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-slate-900/50 lg:hidden"
          onClick={onCloseMobile}
        />
      )}

      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-50 flex flex-col bg-[#111827] text-slate-200 transition-all duration-200 lg:static",
          collapsed ? "lg:w-[72px]" : "lg:w-64",
          mobileOpen ? "w-64 translate-x-0" : "-translate-x-full lg:translate-x-0"
        )}
      >
        <div className="flex h-16 items-center justify-between border-b border-slate-800 px-4">
          <div className="flex items-center gap-2.5 overflow-hidden">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-[#6366F1] to-[#14B8A6] text-xs font-bold text-white">
              MS
            </div>
            {!collapsed && (
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold text-white">MockSarthi</p>
                <p className="truncate text-[11px] text-slate-400">AI Interview Companion</p>
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={onCloseMobile}
            className="rounded-md p-1 text-slate-400 hover:bg-slate-800 hover:text-white lg:hidden"
            aria-label="Close navigation"
          >
            <X className="h-5 w-5" />
          </button>

          <button
            type="button"
            onClick={onToggleCollapse}
            className="hidden rounded-md p-1 text-slate-400 hover:bg-slate-800 hover:text-white lg:inline-flex"
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? (
              <ChevronRight className="h-4 w-4" />
            ) : (
              <ChevronLeft className="h-4 w-4" />
            )}
          </button>
        </div>

        <nav className="flex-1 space-y-1 overflow-y-auto px-2.5 py-4">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.path}
                to={item.path}
                end={item.path === "/"}
                onClick={onCloseMobile}
                title={collapsed ? item.label : undefined}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors",
                    isActive
                      ? "bg-[#6366F1] text-white shadow-xs"
                      : "text-slate-300 hover:bg-slate-800/80 hover:text-white",
                    collapsed && "lg:justify-center lg:px-2"
                  )
                }
              >
                <Icon className="h-4 w-4 shrink-0" />
                {!collapsed && <span className="truncate">{item.label}</span>}
              </NavLink>
            );
          })}
        </nav>

        <div className="border-t border-slate-800 p-3">
          {!collapsed ? (
            <div className="rounded-lg bg-slate-800/60 px-3 py-2 text-xs text-slate-400">
              <p className="font-medium text-slate-200">MockSarthi Workspace</p>
              <p className="mt-0.5 truncate">Interview Readiness Suite</p>
            </div>
          ) : (
            <div className="flex justify-center text-[11px] font-medium text-slate-400">
              PRO
            </div>
          )}
        </div>
      </aside>
    </>
  );
}
