import React, { useEffect, useState } from "react";
import { api, Agent } from "../api/client";
import { useDashboardMessages } from "../api/socketContext";
import { StatusBadge } from "./StatusBadge";

export function AgentsView() {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.listAgents().then(setAgents).catch((e) => setError(String(e)));
  }, []);

  useDashboardMessages((msg) => {
    if (msg.type !== "agent_status") return;
    setAgents((prev) => prev.map((a) => (a.id === msg.payload.id ? { ...a, status: msg.payload.status } : a)));
  });

  return (
    <div>
      <h1>Agents</h1>
      <p className="subtitle">Every agent runs an iperf3 server and can also be picked as the client side of a test.</p>
      {error && <div className="error-banner">{error}</div>}
      <div className="card">
        {agents.length === 0 ? (
          <div className="empty">No agents have registered yet. Deploy one with the agent/ docker-compose.yml.</div>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>VLAN</th>
                <th>Address</th>
                <th>iperf port</th>
                <th>Status</th>
                <th>Last seen</th>
              </tr>
            </thead>
            <tbody>
              {agents.map((a) => (
                <tr key={a.id}>
                  <td>{a.name}</td>
                  <td>{a.vlan_label || "—"}</td>
                  <td>{a.ip_address}</td>
                  <td>{a.iperf_port}</td>
                  <td>
                    <StatusBadge status={a.status} />
                  </td>
                  <td>{a.last_seen_at ? new Date(a.last_seen_at).toLocaleString() : "never"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
