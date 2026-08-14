import React, { useEffect, useState } from "react";
import { api, VpnPeer, VpnPeerConfig } from "../api/client";

function configToEnvBlock(cfg: VpnPeerConfig): string {
  return [
    `AGENT_NAME=${cfg.name}`,
    `WG_PRIVATE_KEY=${cfg.wg_private_key}`,
    `WG_ADDRESS=${cfg.wg_address}`,
    `WG_SERVER_PUBLIC_KEY=${cfg.wg_server_public_key}`,
    `WG_SERVER_ENDPOINT=${cfg.wg_server_endpoint}`,
    `WG_ALLOWED_IPS=${cfg.wg_allowed_ips}`,
  ].join("\n");
}

export function VpnPeersView() {
  const [peers, setPeers] = useState<VpnPeer[]>([]);
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [configFor, setConfigFor] = useState<{ peer: VpnPeer; config: VpnPeerConfig } | null>(null);
  const [submitting, setSubmitting] = useState(false);

  function reload() {
    api.listVpnPeers().then(setPeers).catch((e) => setError(String(e)));
  }

  useEffect(reload, []);

  async function createPeer(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    setSubmitting(true);
    setError(null);
    try {
      const peer = await api.createVpnPeer(name.trim());
      setName("");
      reload();
      const config = await api.getVpnPeerConfig(peer.id);
      setConfigFor({ peer, config });
    } catch (e) {
      setError(String(e));
    } finally {
      setSubmitting(false);
    }
  }

  async function viewConfig(peer: VpnPeer) {
    try {
      const config = await api.getVpnPeerConfig(peer.id);
      setConfigFor({ peer, config });
    } catch (e) {
      setError(String(e));
    }
  }

  async function revoke(peer: VpnPeer) {
    await api.revokeVpnPeer(peer.id);
    if (configFor?.peer.id === peer.id) setConfigFor(null);
    reload();
  }

  return (
    <div>
      <h1>VPN peers</h1>
      <p className="subtitle">
        Agents on VLANs that can't route directly to the controller (or to each other) join this WireGuard overlay
        instead. Add a peer here, then paste its config into that agent's <code>agent/.env</code>.
      </p>
      {error && <div className="error-banner">{error}</div>}

      <div className="card">
        <h2>Add peer</h2>
        <form onSubmit={createPeer}>
          <label>
            Name (should match the agent's AGENT_NAME)
            <input value={name} onChange={(e) => setName(e.target.value)} placeholder="vlan10-host1" />
          </label>
          <button className="primary" type="submit" disabled={submitting}>
            {submitting ? "Generating…" : "Generate peer"}
          </button>
        </form>
      </div>

      <div className="card">
        {peers.length === 0 ? (
          <div className="empty">No VPN peers yet.</div>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Overlay IP</th>
                <th>Created</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {peers.map((p) => (
                <tr key={p.id}>
                  <td>{p.name}</td>
                  <td>{p.overlay_ip}</td>
                  <td>{new Date(p.created_at).toLocaleString()}</td>
                  <td style={{ display: "flex", gap: 8 }}>
                    <button className="ghost" onClick={() => viewConfig(p)}>
                      View config
                    </button>
                    <button className="ghost" onClick={() => revoke(p)}>
                      Revoke
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {configFor && (
        <div className="card">
          <h2>Config for {configFor.peer.name}</h2>
          <p className="subtitle">
            Paste these values into <code>WG_*</code> in that agent's <code>.env</code> (see agent/.env.example), then{" "}
            <code>docker compose up -d --build</code> on that host.
          </p>
          <pre className="config-block">{configToEnvBlock(configFor.config)}</pre>
        </div>
      )}
    </div>
  );
}
