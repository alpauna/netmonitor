import React, { useEffect, useState } from "react";
import { api, Agent } from "../api/client";

export function NewTestView({ onCreated }: { onCreated: () => void }) {
  const [agents, setAgents] = useState<Agent[]>([]);
  const [clientId, setClientId] = useState("");
  const [serverId, setServerId] = useState("");
  const [protocol, setProtocol] = useState<"tcp" | "udp">("tcp");
  const [streams, setStreams] = useState(1);
  const [duration, setDuration] = useState(10);
  const [scheduledAt, setScheduledAt] = useState("");
  const [bothDirections, setBothDirections] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.listAgents().then(setAgents).catch((e) => setError(String(e)));
  }, []);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (!clientId || !serverId) {
      setError("pick both a client and a server agent");
      return;
    }
    if (clientId === serverId) {
      setError("client and server must be different agents");
      return;
    }
    setSubmitting(true);
    try {
      const scheduled_start_at = scheduledAt ? new Date(scheduledAt).toISOString() : null;
      await api.createTest({
        client_agent_id: clientId,
        server_agent_id: serverId,
        protocol,
        streams,
        duration_seconds: duration,
        scheduled_start_at,
      });
      if (bothDirections) {
        await api.createTest({
          client_agent_id: serverId,
          server_agent_id: clientId,
          protocol,
          streams,
          duration_seconds: duration,
          scheduled_start_at,
        });
      }
      onCreated();
    } catch (e) {
      setError(String(e));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div>
      <h1>New throughput test</h1>
      <p className="subtitle">
        Pick which agent plays client and which plays server for this run — any agent can act as either, so pair
        them however you need to exercise the path you care about.
      </p>
      {error && <div className="error-banner">{error}</div>}
      <div className="card">
        <form onSubmit={submit}>
          <label>
            Client agent (initiates the test)
            <select value={clientId} onChange={(e) => setClientId(e.target.value)}>
              <option value="">Select an agent</option>
              {agents.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name} {a.vlan_label ? `(${a.vlan_label})` : ""}
                </option>
              ))}
            </select>
          </label>
          <label>
            Server agent (receives the test)
            <select value={serverId} onChange={(e) => setServerId(e.target.value)}>
              <option value="">Select an agent</option>
              {agents.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name} {a.vlan_label ? `(${a.vlan_label})` : ""}
                </option>
              ))}
            </select>
          </label>
          <label>
            Protocol
            <select value={protocol} onChange={(e) => setProtocol(e.target.value as "tcp" | "udp")}>
              <option value="tcp">TCP</option>
              <option value="udp">UDP</option>
            </select>
          </label>
          <label>
            Parallel streams
            <input type="number" min={1} max={16} value={streams} onChange={(e) => setStreams(Number(e.target.value))} />
          </label>
          <label>
            Duration (seconds)
            <input type="number" min={1} max={3600} value={duration} onChange={(e) => setDuration(Number(e.target.value))} />
          </label>
          <label>
            Scheduled start (optional — leave blank to run now)
            <input type="datetime-local" value={scheduledAt} onChange={(e) => setScheduledAt(e.target.value)} />
          </label>
          <label style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
            <input type="checkbox" checked={bothDirections} onChange={(e) => setBothDirections(e.target.checked)} />
            Also run the reverse direction (server → client)
          </label>
          <button className="primary" type="submit" disabled={submitting}>
            {submitting ? "Starting…" : "Start test"}
          </button>
        </form>
      </div>
    </div>
  );
}
