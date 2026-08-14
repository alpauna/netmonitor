import React, { useEffect, useState } from "react";
import { Line, LineChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api, Agent, PingMonitor, PingResult } from "../api/client";
import { useDashboardMessages } from "../api/socketContext";

function agentName(agents: Agent[], id: string): string {
  return agents.find((a) => a.id === id)?.name ?? id.slice(0, 8);
}

const MAX_POINTS = 200;

function MonitorChart({ monitor, agents }: { monitor: PingMonitor; agents: Agent[] }) {
  const [results, setResults] = useState<PingResult[]>([]);

  useEffect(() => {
    const since = new Date(Date.now() - 30 * 60 * 1000).toISOString();
    api
      .getMonitorResults(monitor.id, since)
      .then(setResults)
      .catch(() => {});
  }, [monitor.id]);

  useDashboardMessages((msg) => {
    if (msg.type !== "ping_result" || msg.payload.monitor_id !== monitor.id) return;
    setResults((prev) => [...prev.slice(-MAX_POINTS + 1), msg.payload]);
  });

  const data = results.map((r) => ({
    t: new Date(r.recorded_at).toLocaleTimeString(),
    rtt_ms: r.rtt_ms,
    packet_loss_pct: r.packet_loss_pct,
  }));

  return (
    <div className="card">
      <h2>
        {agentName(agents, monitor.agent_a_id)} ↔ {agentName(agents, monitor.agent_b_id)}
        {!monitor.enabled && " (disabled)"}
      </h2>
      {data.length === 0 ? (
        <div className="empty">No ping results yet.</div>
      ) : (
        <>
          <ResponsiveContainer width="100%" height={160}>
            <LineChart data={data} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--gridline)" vertical={false} />
              <XAxis dataKey="t" stroke="var(--baseline)" tick={{ fill: "var(--text-muted)", fontSize: 11 }} minTickGap={40} />
              <YAxis
                stroke="var(--baseline)"
                tick={{ fill: "var(--text-muted)", fontSize: 11 }}
                label={{ value: "ms", angle: -90, position: "insideLeft", fill: "var(--text-muted)", fontSize: 12 }}
              />
              <Tooltip
                contentStyle={{ background: "var(--surface-1)", border: "1px solid var(--border)", fontSize: 13 }}
                formatter={(value: number) => [`${value?.toFixed(1)} ms`, "RTT"]}
              />
              <Line type="monotone" dataKey="rtt_ms" stroke="var(--series-1)" strokeWidth={2} dot={false} isAnimationActive={false} />
            </LineChart>
          </ResponsiveContainer>
          <ResponsiveContainer width="100%" height={120}>
            <LineChart data={data} margin={{ top: 8, right: 16, left: 0, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--gridline)" vertical={false} />
              <XAxis dataKey="t" stroke="var(--baseline)" tick={{ fill: "var(--text-muted)", fontSize: 11 }} minTickGap={40} />
              <YAxis
                domain={[0, 100]}
                stroke="var(--baseline)"
                tick={{ fill: "var(--text-muted)", fontSize: 11 }}
                label={{ value: "% loss", angle: -90, position: "insideLeft", fill: "var(--text-muted)", fontSize: 12 }}
              />
              <Tooltip
                contentStyle={{ background: "var(--surface-1)", border: "1px solid var(--border)", fontSize: 13 }}
                formatter={(value: number) => [`${value.toFixed(0)}%`, "Packet loss"]}
              />
              <Line
                type="monotone"
                dataKey="packet_loss_pct"
                stroke="var(--series-2)"
                strokeWidth={2}
                dot={false}
                isAnimationActive={false}
              />
            </LineChart>
          </ResponsiveContainer>
        </>
      )}
    </div>
  );
}

export function PingMonitorsView() {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [monitors, setMonitors] = useState<PingMonitor[]>([]);
  const [agentAId, setAgentAId] = useState("");
  const [agentBId, setAgentBId] = useState("");
  const [interval, setInterval_] = useState(5);
  const [error, setError] = useState<string | null>(null);

  function reload() {
    Promise.all([api.listAgents(), api.listMonitors()])
      .then(([a, m]) => {
        setAgents(a);
        setMonitors(m);
      })
      .catch((e) => setError(String(e)));
  }

  useEffect(reload, []);

  async function createMonitor(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (!agentAId || !agentBId || agentAId === agentBId) {
      setError("pick two different agents");
      return;
    }
    try {
      await api.createMonitor({ agent_a_id: agentAId, agent_b_id: agentBId, interval_seconds: interval, enabled: true });
      reload();
    } catch (e) {
      setError(String(e));
    }
  }

  async function toggle(m: PingMonitor) {
    await api.updateMonitor(m.id, { enabled: !m.enabled });
    reload();
  }

  async function remove(m: PingMonitor) {
    await api.deleteMonitor(m.id);
    reload();
  }

  return (
    <div>
      <h1>Ping monitors</h1>
      <p className="subtitle">Continuous latency, jitter, and packet-loss tracking between agent pairs.</p>
      {error && <div className="error-banner">{error}</div>}

      <div className="card">
        <h2>Add monitor</h2>
        <form onSubmit={createMonitor}>
          <label>
            Agent A
            <select value={agentAId} onChange={(e) => setAgentAId(e.target.value)}>
              <option value="">Select an agent</option>
              {agents.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Agent B
            <select value={agentBId} onChange={(e) => setAgentBId(e.target.value)}>
              <option value="">Select an agent</option>
              {agents.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Ping interval (seconds)
            <input type="number" min={1} max={300} value={interval} onChange={(e) => setInterval_(Number(e.target.value))} />
          </label>
          <button className="primary" type="submit">
            Add monitor
          </button>
        </form>
      </div>

      {monitors.length === 0 ? (
        <div className="card">
          <div className="empty">No ping monitors configured yet.</div>
        </div>
      ) : (
        monitors.map((m) => (
          <div key={m.id}>
            <MonitorChart monitor={m} agents={agents} />
            <div style={{ display: "flex", gap: 8, marginTop: -10, marginBottom: 16 }}>
              <button className="ghost" onClick={() => toggle(m)}>
                {m.enabled ? "Disable" : "Enable"}
              </button>
              <button className="ghost" onClick={() => remove(m)}>
                Remove
              </button>
            </div>
          </div>
        ))
      )}
    </div>
  );
}
