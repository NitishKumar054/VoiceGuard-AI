import { useCallback, useEffect, useState } from "react";
import { api } from "./api/client";
import { Sidebar } from "./components/Sidebar";
import { TopBar } from "./components/TopBar";
import { AuditLogsPage } from "./pages/AuditLogsPage";
import { BatchPage } from "./pages/BatchPage";
import { ConversationsPage } from "./pages/ConversationsPage";
import { OverviewPage } from "./pages/OverviewPage";
import { PoliciesPage } from "./pages/PoliciesPage";
import { ReportsPage } from "./pages/ReportsPage";
import { SettingsPage } from "./pages/SettingsPage";
import type { AlertItem, HealthStatus, NavPage, OverviewMetrics } from "./types";

export default function App() {
  const [activePage, setActivePage] = useState<NavPage>("overview");
  const [searchQuery, setSearchQuery] = useState("");
  const [daysFilter, setDaysFilter] = useState(7);
  const [dataSourceFilter, setDataSourceFilter] = useState("all");
  const [selectedCallId, setSelectedCallId] = useState<string | null>(null);

  const [overview, setOverview] = useState<OverviewMetrics | null>(null);
  const [overviewLoading, setOverviewLoading] = useState(true);
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [alerts, setAlerts] = useState<AlertItem[]>([]);

  const refreshGlobalData = useCallback(() => {
    setOverviewLoading(true);
    api
      .getOverview({
        days: daysFilter,
        dataSource: dataSourceFilter,
        search: searchQuery || undefined,
      })
      .then(setOverview)
      .catch(() => {})
      .finally(() => setOverviewLoading(false));

    api.getHealth().then(setHealth).catch(() => {});
    api.getAlerts().then((r) => setAlerts(r.alerts)).catch(() => {});
  }, [daysFilter, dataSourceFilter, searchQuery]);

  useEffect(() => {
    refreshGlobalData();
  }, [refreshGlobalData]);

  const handleInspectCall = (callId: string) => {
    setSelectedCallId(callId);
    setActivePage("conversations");
  };

  const handleAcknowledgeAlert = async (alertId: number) => {
    await api.acknowledgeAlert(alertId);
    refreshGlobalData();
  };

  return (
    <div className="min-h-screen flex bg-[#F4F6FA] text-slate-900">
      <Sidebar activePage={activePage} onSelectPage={setActivePage} health={health} />

      <div className="flex-1 min-w-0 flex flex-col">
        <TopBar
          activePage={activePage}
          searchQuery={searchQuery}
          onSearchChange={setSearchQuery}
          daysFilter={daysFilter}
          onDaysChange={setDaysFilter}
          dataSourceFilter={dataSourceFilter}
          onDataSourceChange={setDataSourceFilter}
          alerts={alerts}
          onAcknowledgeAlert={handleAcknowledgeAlert}
        />

        <main className="flex-1 p-6 max-w-[1440px] w-full mx-auto">
          {activePage === "overview" && (
            <OverviewPage
              metrics={overview}
              loading={overviewLoading}
              onInspectCall={handleInspectCall}
              onViewAllCalls={() => setActivePage("audit")}
            />
          )}
          {activePage === "conversations" && (
            <ConversationsPage
              selectedCallId={selectedCallId}
              onAnalysisComplete={refreshGlobalData}
            />
          )}
          {activePage === "batch" && <BatchPage onBatchComplete={refreshGlobalData} />}
          {activePage === "policies" && <PoliciesPage />}
          {activePage === "reports" && <ReportsPage dataSourceFilter={dataSourceFilter} />}
          {activePage === "audit" && (
            <AuditLogsPage
              globalSearch={searchQuery}
              dataSourceFilter={dataSourceFilter}
              onInspectCall={handleInspectCall}
            />
          )}
          {activePage === "settings" && <SettingsPage health={health} />}
        </main>
      </div>
    </div>
  );
}
