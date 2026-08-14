import React, { useEffect, useState } from "react";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, Agent, ThroughputTest, ThroughputTestDetail } from "../api/client";
import { useDashboardMessages } from "../api/socketContext";

function agentName(agents: Agent[], id: string): string {
  return agents.find((a) => a.id === id)?.name ?? id.slice(0, 8);
}

function statusColor(status: string): string {
  if (status === "completed") return "var(--status-good)";
  if (status === "failed") return "var(--status-critical)";
  return "var(--text-muted)";
}

export function TestHistoryView({ refreshKey }: { refreshKey: number }) {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [tests, setTests] = useState<ThroughputTest[]>([]);
  const [selected, setSelected] = useState<ThroughputTestDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  function reload() {
    Promise.all([api.listAgents(), api.listTests()])
      .then(([a, t]) => {
        setAgents(a);
        setTests(t);
      })
      .catch((e) => setError(String(e)));
  }

  useEffect(reload, [refreshKey]);

  useDashboardMessages((msg) => {
    if (msg.type !== "test_updated") return;
    setTests((prev) => {
      const idx = prev.findIndex((t) => t.id === msg.payload.id);
      if (idx === -1) return [msg.payload, ...prev];
      const next = [...prev];
      next[idx] = { ...next[idx], ...msg.payload };
      return next;
    });
    setSelected((prev) => (prev && prev.id === msg.payload.id ? { ...prev, ...msg.payload } : prev));
  });

  async function openTest(id: string) {
    try {
      const detail = await api.getTest(id);
      setSelected(detail);
    } catch (e) {
      setError(String(e));
    }
  }

  return (
    <div>
      <h1>Test history</h1>
      <p className="subtitle">Scheduled, running, and completed throughput tests.</p>
      {error && <div className="error-banner">{error}</div>}

      <div className="card">
        {tests.length === 0 ? (
          <div className="empty">No tests yet — start one from the New Test tab.</div>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Client → Server</th>
                <th>Protocol</th>
                <th>Duration</th>
                <th>Status</th>
                <th>Avg Mbps</th>
                <th>Started</th>
              </tr>
            </thead>
            <tbody>
              {tests.map((t) => (
                <tr key={t.id} className="clickable" onClick={() => openTest(t.id)}>
                  <td>
                    {agentName(agents, t.client_agent_id)} → {agentName(agents, t.server_agent_id)}
                  </td>
                  <td>{t.protocol.toUpperCase()}</td>
                  <td>{t.duration_seconds}s</td>
                  <td style={{ color: statusColor(t.status) }}>{t.status}</td>
                  <td>{t.summary_mbps != null ? t.summary_mbps.toFixed(1) : "—"}</td>
                  <td>{t.started_at ? new Date(t.started_at).toLocaleString() : "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {selected && (
        <div className="card">
          <h2>
            {agentName(agents, selected.client_agent_id)} → {agentName(agents, selected.server_agent_id)} —{" "}
            {selected.protocol.toUpperCase()}, {selected.duration_seconds}s
          </h2>
          {selected.status === "failed" && <div className="error-banner">{selected.error_message}</div>}
          {selected.intervals.length > 0 ? (
            <ResponsiveContainer width="100%" height={260}>
              <AreaChart data={selected.intervals} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--gridline)" vertical={false} />
                <XAxis
                  dataKey="interval_start_s"
                  tickFormatter={(v) => `${v}s`}
                  stroke="var(--baseline)"
                  tick={{ fill: "var(--text-muted)", fontSize: 12 }}
                />
                <YAxis
                  tickFormatter={(v) => `${v}`}
                  stroke="var(--baseline)"
                  tick={{ fill: "var(--text-muted)", fontSize: 12 }}
                  label={{ value: "Mbps", angle: -90, position: "insideLeft", fill: "var(--text-muted)", fontSize: 12 }}
                />
                <Tooltip
                  contentStyle={{ background: "var(--surface-1)", border: "1px solid var(--border)", fontSize: 13 }}
                  formatter={(value: number) => [`${value.toFixed(1)} Mbps`, "Bandwidth"]}
                  labelFormatter={(label) => `t = ${label}s`}
                />
                <Area
                  type="monotone"
                  dataKey="bandwidth_mbps"
                  stroke="var(--series-1)"
                  strokeWidth={2}
                  fill="var(--series-1)"
                  fillOpacity={0.15}
                  isAnimationActive={false}
                />
              </AreaChart>
            </ResponsiveContainer>
          ) : (
            <div className="empty">{selected.status === "running" ? "Test in progress…" : "No interval data."}</div>
          )}
        </div>
      )}
    </div>
  );
}
