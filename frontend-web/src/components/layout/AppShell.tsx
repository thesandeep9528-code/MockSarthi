import { useEffect, useState } from "react";
import { Outlet, useLocation } from "react-router-dom";
import { NAV_ITEMS, Sidebar } from "@/components/layout/Sidebar";
import { TopBar } from "@/components/layout/TopBar";
import { fetchHealth, type HealthResponse } from "@/lib/api";

export function AppShell() {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const location = useLocation();

  const currentNav = NAV_ITEMS.find((item) => item.path === location.pathname);
  const pageTitle = currentNav?.label ?? "MockSarthi";

  useEffect(() => {
    let active = true;
    fetchHealth()
      .then((res) => {
        if (active) {
          setHealth(res);
          setHealthError(null);
        }
      })
      .catch((err: Error) => {
        if (active) {
          setHealthError(err.message);
        }
      });
    return () => {
      active = false;
    };
  }, []);

  return (
    <div className="flex min-h-screen bg-[#F8FAFC] text-[#0F172A]">
      <Sidebar
        collapsed={collapsed}
        onToggleCollapse={() => setCollapsed((c) => !c)}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />

      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar
          title={pageTitle}
          health={health}
          healthError={healthError}
          onOpenMobileMenu={() => setMobileOpen(true)}
        />

        <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6">
          <Outlet context={{ health, healthError }} />
        </main>
      </div>
    </div>
  );
}
