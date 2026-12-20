import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "@/components/layout/AppShell";
import { getAuthToken } from "@/lib/api";
import { AnalyticsPage } from "@/pages/AnalyticsPage";
import { DashboardPage } from "@/pages/DashboardPage";
import { HistoryPage } from "@/pages/HistoryPage";
import { InterviewPage } from "@/pages/InterviewPage";
import { JDAnalysisPage } from "@/pages/JDAnalysisPage";
import { LoginPage } from "@/pages/LoginPage";
import { PersonalizationPage } from "@/pages/PersonalizationPage";
import { PlannerPage } from "@/pages/PlannerPage";
import { ResumePage } from "@/pages/ResumePage";
import { SettingsPage } from "@/pages/SettingsPage";

function RequireAuth() {
  if (!getAuthToken()) {
    return <Navigate to="/login" replace />;
  }
  return <AppShell />;
}

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route element={<RequireAuth />}>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/resume" element={<ResumePage />} />
          <Route path="/jd-analysis" element={<JDAnalysisPage />} />
          <Route path="/interview" element={<InterviewPage />} />
          <Route path="/history" element={<HistoryPage />} />
          <Route path="/analytics" element={<AnalyticsPage />} />
          <Route path="/personalization" element={<PersonalizationPage />} />
          <Route path="/planner" element={<PlannerPage />} />
          <Route path="/settings" element={<SettingsPage />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
