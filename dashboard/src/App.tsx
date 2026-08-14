import React, { useState } from "react";
import { DashboardSocketProvider } from "./api/socketContext";
import { AgentsView } from "./components/AgentsView";
import { NewTestView } from "./components/NewTestView";
import { TestHistoryView } from "./components/TestHistoryView";
import { PingMonitorsView } from "./components/PingMonitorsView";
import { VpnPeersView } from "./components/VpnPeersView";
import { TopologyView } from "./components/TopologyView";

type Tab = "agents" | "new-test" | "history" | "monitors" | "vpn" | "topology";

const TABS: { id: Tab; label: string }[] = [
  { id: "agents", label: "Agents" },
  { id: "new-test", label: "New Test" },
  { id: "history", label: "Test History" },
  { id: "monitors", label: "Ping Monitors" },
  { id: "vpn", label: "VPN Peers" },
  { id: "topology", label: "Topology" },
];

export function App() {
  const [tab, setTab] = useState<Tab>("agents");
  const [historyRefreshKey, setHistoryRefreshKey] = useState(0);

  return (
    <DashboardSocketProvider>
      <header>
        <h1 style={{ marginBottom: 0 }}>NetMonitor</h1>
      </header>
      <nav className="tabs">
        {TABS.map((t) => (
          <button key={t.id} className={tab === t.id ? "active" : ""} onClick={() => setTab(t.id)}>
            {t.label}
          </button>
        ))}
      </nav>

      {tab === "agents" && <AgentsView />}
      {tab === "new-test" && (
        <NewTestView
          onCreated={() => {
            setHistoryRefreshKey((k) => k + 1);
            setTab("history");
          }}
        />
      )}
      {tab === "history" && <TestHistoryView refreshKey={historyRefreshKey} />}
      {tab === "monitors" && <PingMonitorsView />}
      {tab === "vpn" && <VpnPeersView />}
      {tab === "topology" && <TopologyView />}
    </DashboardSocketProvider>
  );
}
