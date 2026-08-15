import React, { useEffect, useState } from "react";
import { api, Device, DeviceKind, DeviceQueryResult, Interface, InterfaceVlanMode, TopologyLink, Vlan } from "../api/client";

type SubTab = "devices" | "vlans" | "links";

function InterfacesPanel({ device, vlans }: { device: Device; vlans: Vlan[] }) {
  const [interfaces, setInterfaces] = useState<Interface[]>([]);
  const [name, setName] = useState("");
  const [alias, setAlias] = useState("");
  const [parentId, setParentId] = useState("");
  const [mac, setMac] = useState("");
  const [error, setError] = useState<string | null>(null);

  function reload() {
    api.listInterfaces(device.id).then(setInterfaces).catch((e) => setError(String(e)));
  }

  useEffect(reload, [device.id]);

  async function addInterface(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    try {
      await api.createInterface({
        device_id: device.id,
        name: name.trim(),
        alias: alias.trim() || null,
        parent_interface_id: parentId || null,
        mac_address: mac.trim() || null,
      });
      setName("");
      setAlias("");
      setParentId("");
      setMac("");
      reload();
    } catch (e) {
      setError(String(e));
    }
  }

  async function removeInterface(id: string) {
    await api.deleteInterface(id);
    reload();
  }

  async function attach(interfaceId: string, vlanId: string, mode: InterfaceVlanMode) {
    if (!vlanId) return;
    await api.attachVlan(interfaceId, vlanId, mode);
    reload();
  }

  async function detach(interfaceId: string, vlanId: string) {
    await api.detachVlan(interfaceId, vlanId);
    reload();
  }

  return (
    <div style={{ padding: "8px 0 8px 20px", borderLeft: "2px solid var(--gridline)", marginLeft: 8 }}>
      {error && <div className="error-banner">{error}</div>}
      {interfaces.length === 0 ? (
        <div className="empty">No interfaces yet.</div>
      ) : (
        <table>
          <thead>
            <tr>
              <th>Name</th>
              <th>Alias</th>
              <th>Parent</th>
              <th>MAC</th>
              <th>VLANs</th>
              <th>Agents</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {interfaces.map((iface) => (
              <tr key={iface.id}>
                <td>{iface.name}</td>
                <td>{iface.alias || "—"}</td>
                <td>{interfaces.find((i) => i.id === iface.parent_interface_id)?.name ?? "—"}</td>
                <td>{iface.mac_address || "—"}</td>
                <td>
                  {iface.vlan_links.map((vl) => (
                    <span key={vl.id} style={{ marginRight: 6 }}>
                      {vl.vlan.label} ({vl.mode})
                      <button className="ghost" style={{ padding: "1px 6px", marginLeft: 2 }} onClick={() => detach(iface.id, vl.vlan_id)}>
                        x
                      </button>
                    </span>
                  ))}
                  <AttachVlanControl vlans={vlans} onAttach={(vlanId, mode) => attach(iface.id, vlanId, mode)} />
                </td>
                <td>
                  {iface.agents.length === 0
                    ? "—"
                    : iface.agents.map((a) => `${a.name} (${a.status})`).join(", ")}
                </td>
                <td>
                  <button className="ghost" onClick={() => removeInterface(iface.id)}>
                    Remove
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <form onSubmit={addInterface} style={{ marginTop: 10, flexDirection: "row", flexWrap: "wrap", gap: 8, alignItems: "flex-end" }}>
        <label style={{ minWidth: 100 }}>
          Name
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="eno1" />
        </label>
        <label style={{ minWidth: 120 }}>
          Alias
          <input value={alias} onChange={(e) => setAlias(e.target.value)} placeholder="data uplink" />
        </label>
        <label style={{ minWidth: 140 }}>
          Parent interface
          <select value={parentId} onChange={(e) => setParentId(e.target.value)}>
            <option value="">None</option>
            {interfaces.map((i) => (
              <option key={i.id} value={i.id}>
                {i.name}
              </option>
            ))}
          </select>
        </label>
        <label style={{ minWidth: 140 }}>
          MAC address
          <input value={mac} onChange={(e) => setMac(e.target.value)} placeholder="optional" />
        </label>
        <button className="primary" type="submit">
          Add interface
        </button>
      </form>
    </div>
  );
}

function AttachVlanControl({ vlans, onAttach }: { vlans: Vlan[]; onAttach: (vlanId: string, mode: InterfaceVlanMode) => void }) {
  const [vlanId, setVlanId] = useState("");
  const [mode, setMode] = useState<InterfaceVlanMode>("tagged");

  return (
    <span style={{ display: "inline-flex", gap: 4, alignItems: "center" }}>
      <select value={vlanId} onChange={(e) => setVlanId(e.target.value)} style={{ padding: "2px 4px" }}>
        <option value="">+ attach VLAN</option>
        {vlans.map((v) => (
          <option key={v.id} value={v.id}>
            {v.vlan_id} {v.label}
          </option>
        ))}
      </select>
      {vlanId && (
        <>
          <select value={mode} onChange={(e) => setMode(e.target.value as InterfaceVlanMode)} style={{ padding: "2px 4px" }}>
            <option value="tagged">tagged</option>
            <option value="access">access</option>
            <option value="native">native</option>
          </select>
          <button
            className="ghost"
            style={{ padding: "2px 8px" }}
            onClick={() => {
              onAttach(vlanId, mode);
              setVlanId("");
            }}
          >
            add
          </button>
        </>
      )}
    </span>
  );
}

function DeviceQueryPanel({ device }: { device: Device }) {
  const [credUser, setCredUser] = useState("");
  const [credPassword, setCredPassword] = useState("");
  const [operation, setOperation] = useState("get_vlans");
  const [results, setResults] = useState<DeviceQueryResult[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function reloadResults() {
    api.listDeviceQueryResults(device.id).then(setResults).catch((e) => setError(String(e)));
  }

  useEffect(reloadResults, [device.id]);

  async function saveCredentials(e: React.FormEvent) {
    e.preventDefault();
    try {
      await api.setDeviceCredentials(device.id, { ssh_user: credUser || "admin", ssh_password: credPassword });
      setCredPassword("");
    } catch (e) {
      setError(String(e));
    }
  }

  async function runQuery() {
    setBusy(true);
    setError(null);
    try {
      await api.queryDevice(device.id, operation);
      // results arrive over the agent's WS round-trip -- poll briefly rather
      // than assuming a fixed delay.
      for (let i = 0; i < 8; i++) {
        await new Promise((r) => setTimeout(r, 1500));
        const latest = await api.listDeviceQueryResults(device.id);
        if (latest[0] && new Date(latest[0].recorded_at).getTime() > Date.now() - 15000) {
          setResults(latest);
          break;
        }
      }
      reloadResults();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div style={{ marginTop: 16, paddingTop: 16, borderTop: "1px solid var(--gridline)" }}>
      <h2>Query ({device.required_capability})</h2>
      {error && <div className="error-banner">{error}</div>}
      <form onSubmit={saveCredentials} style={{ flexDirection: "row", flexWrap: "wrap", gap: 8, alignItems: "flex-end", marginBottom: 12 }}>
        <label style={{ minWidth: 120 }}>
          Username
          <input value={credUser} onChange={(e) => setCredUser(e.target.value)} placeholder="admin" />
        </label>
        <label style={{ minWidth: 160 }}>
          Password
          <input type="password" value={credPassword} onChange={(e) => setCredPassword(e.target.value)} placeholder="write-only" />
        </label>
        <button className="ghost" type="submit">
          Set credentials
        </button>
      </form>
      <div style={{ display: "flex", gap: 8, alignItems: "center", marginBottom: 12 }}>
        <select value={operation} onChange={(e) => setOperation(e.target.value)}>
          <option value="get_system_info">get_system_info</option>
          <option value="get_vlans">get_vlans</option>
          <option value="get_interfaces">get_interfaces</option>
        </select>
        <button className="primary" onClick={runQuery} disabled={busy}>
          {busy ? "Querying…" : "Query now"}
        </button>
      </div>
      {results.length === 0 ? (
        <div className="empty">No query results yet.</div>
      ) : (
        <div>
          {results.map((r) => (
            <div key={r.id} className="card">
              <div style={{ fontSize: 13, color: "var(--text-secondary)", marginBottom: 6 }}>
                {r.operation} — <span style={{ color: r.status === "ok" ? "var(--status-good)" : "var(--status-critical)" }}>{r.status}</span> — {new Date(r.recorded_at).toLocaleString()}
              </div>
              {r.error_message && <div className="error-banner">{r.error_message}</div>}
              {r.result != null && <pre className="config-block">{JSON.stringify(r.result, null, 2)}</pre>}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function DevicesPanel({ vlans }: { vlans: Vlan[] }) {
  const [devices, setDevices] = useState<Device[]>([]);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [kind, setKind] = useState<DeviceKind>("server");
  const [managementIp, setManagementIp] = useState("");
  const [notes, setNotes] = useState("");
  const [requiredCapability, setRequiredCapability] = useState("");
  const [error, setError] = useState<string | null>(null);

  function reload() {
    api.listDevices().then(setDevices).catch((e) => setError(String(e)));
  }

  useEffect(reload, []);

  async function addDevice(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) return;
    try {
      await api.createDevice({
        name: name.trim(),
        kind,
        management_ip: managementIp.trim() || null,
        notes: notes.trim() || null,
        required_capability: requiredCapability.trim() || null,
      });
      setName("");
      setManagementIp("");
      setNotes("");
      setRequiredCapability("");
      reload();
    } catch (e) {
      setError(String(e));
    }
  }

  async function removeDevice(id: string) {
    await api.deleteDevice(id);
    if (expanded === id) setExpanded(null);
    reload();
  }

  return (
    <div>
      {error && <div className="error-banner">{error}</div>}
      <div className="card">
        <h2>Add device</h2>
        <form onSubmit={addDevice} style={{ flexDirection: "row", flexWrap: "wrap", gap: 8, alignItems: "flex-end" }}>
          <label style={{ minWidth: 140 }}>
            Name
            <input value={name} onChange={(e) => setName(e.target.value)} placeholder="pve3" />
          </label>
          <label style={{ minWidth: 120 }}>
            Kind
            <select value={kind} onChange={(e) => setKind(e.target.value as DeviceKind)}>
              <option value="server">server</option>
              <option value="switch">switch</option>
              <option value="storage">storage</option>
              <option value="other">other</option>
            </select>
          </label>
          <label style={{ minWidth: 140 }}>
            Management IP
            <input value={managementIp} onChange={(e) => setManagementIp(e.target.value)} placeholder="optional" />
          </label>
          <label style={{ minWidth: 160 }}>
            Notes
            <input value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="optional" />
          </label>
          <label style={{ minWidth: 160 }}>
            Required capability
            <input
              value={requiredCapability}
              onChange={(e) => setRequiredCapability(e.target.value)}
              placeholder="e.g. tplink_cli"
            />
          </label>
          <button className="primary" type="submit">
            Add device
          </button>
        </form>
      </div>

      <div className="card">
        {devices.length === 0 ? (
          <div className="empty">No devices yet.</div>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Kind</th>
                <th>Management IP</th>
                <th>Capability</th>
                <th>Notes</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {devices.map((d) => (
                <React.Fragment key={d.id}>
                  <tr className="clickable" onClick={() => setExpanded(expanded === d.id ? null : d.id)}>
                    <td>{expanded === d.id ? "▾ " : "▸ "}{d.name}</td>
                    <td>{d.kind}</td>
                    <td>{d.management_ip || "—"}</td>
                    <td>{d.required_capability || "—"}</td>
                    <td>{d.notes || "—"}</td>
                    <td>
                      <button
                        className="ghost"
                        onClick={(e) => {
                          e.stopPropagation();
                          removeDevice(d.id);
                        }}
                      >
                        Remove
                      </button>
                    </td>
                  </tr>
                  {expanded === d.id && (
                    <tr>
                      <td colSpan={6}>
                        <InterfacesPanel device={d} vlans={vlans} />
                        {d.required_capability && <DeviceQueryPanel device={d} />}
                      </td>
                    </tr>
                  )}
                </React.Fragment>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}

function VlansPanel({ vlans, reload }: { vlans: Vlan[]; reload: () => void }) {
  const [vlanId, setVlanId] = useState("");
  const [label, setLabel] = useState("");
  const [subnet, setSubnet] = useState("");
  const [hasGateway, setHasGateway] = useState(true);
  const [gatewayIp, setGatewayIp] = useState("");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function addVlan(e: React.FormEvent) {
    e.preventDefault();
    if (!vlanId || !label.trim()) return;
    try {
      await api.createVlan({
        vlan_id: Number(vlanId),
        label: label.trim(),
        subnet_cidr: subnet.trim() || null,
        has_gateway: hasGateway,
        gateway_ip: hasGateway ? gatewayIp.trim() || null : null,
        notes: notes.trim() || null,
      });
      setVlanId("");
      setLabel("");
      setSubnet("");
      setGatewayIp("");
      setNotes("");
      reload();
    } catch (e) {
      setError(String(e));
    }
  }

  async function removeVlan(id: string) {
    await api.deleteVlan(id);
    reload();
  }

  return (
    <div>
      {error && <div className="error-banner">{error}</div>}
      <div className="card">
        <h2>Add VLAN</h2>
        <form onSubmit={addVlan} style={{ flexDirection: "row", flexWrap: "wrap", gap: 8, alignItems: "flex-end" }}>
          <label style={{ minWidth: 80 }}>
            VLAN ID
            <input type="number" value={vlanId} onChange={(e) => setVlanId(e.target.value)} placeholder="7" />
          </label>
          <label style={{ minWidth: 120 }}>
            Label
            <input value={label} onChange={(e) => setLabel(e.target.value)} placeholder="MGMT" />
          </label>
          <label style={{ minWidth: 140 }}>
            Subnet
            <input value={subnet} onChange={(e) => setSubnet(e.target.value)} placeholder="192.168.7.0/24" />
          </label>
          <label style={{ flexDirection: "row", alignItems: "center", gap: 6, minWidth: 140 }}>
            <input type="checkbox" checked={hasGateway} onChange={(e) => setHasGateway(e.target.checked)} />
            Has gateway
          </label>
          {hasGateway && (
            <label style={{ minWidth: 140 }}>
              Gateway IP
              <input value={gatewayIp} onChange={(e) => setGatewayIp(e.target.value)} placeholder="192.168.7.1" />
            </label>
          )}
          <label style={{ minWidth: 160 }}>
            Notes
            <input value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="optional" />
          </label>
          <button className="primary" type="submit">
            Add VLAN
          </button>
        </form>
      </div>

      <div className="card">
        {vlans.length === 0 ? (
          <div className="empty">No VLANs documented yet.</div>
        ) : (
          <table>
            <thead>
              <tr>
                <th>VLAN ID</th>
                <th>Label</th>
                <th>Subnet</th>
                <th>Gateway</th>
                <th>Notes</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {vlans.map((v) => (
                <tr key={v.id}>
                  <td>{v.vlan_id}</td>
                  <td>{v.label}</td>
                  <td>{v.subnet_cidr || "—"}</td>
                  <td>{v.has_gateway ? v.gateway_ip || "yes" : "flat / no gateway"}</td>
                  <td>{v.notes || "—"}</td>
                  <td>
                    <button className="ghost" onClick={() => removeVlan(v.id)}>
                      Remove
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}

function LinksPanel({ devices, interfaces }: { devices: Device[]; interfaces: Interface[] }) {
  const [links, setLinks] = useState<TopologyLink[]>([]);
  const [deviceAId, setDeviceAId] = useState("");
  const [ifaceAId, setIfaceAId] = useState("");
  const [deviceBId, setDeviceBId] = useState("");
  const [ifaceBId, setIfaceBId] = useState("");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState<string | null>(null);

  function reload() {
    api.listLinks().then(setLinks).catch((e) => setError(String(e)));
  }

  useEffect(reload, []);

  async function addLink(e: React.FormEvent) {
    e.preventDefault();
    if (!ifaceAId || !ifaceBId) {
      setError("pick an interface on each side");
      return;
    }
    try {
      await api.createLink({ interface_a_id: ifaceAId, interface_b_id: ifaceBId, notes: notes.trim() || null });
      setDeviceAId("");
      setIfaceAId("");
      setDeviceBId("");
      setIfaceBId("");
      setNotes("");
      reload();
    } catch (e) {
      setError(String(e));
    }
  }

  async function removeLink(id: string) {
    await api.deleteLink(id);
    reload();
  }

  const ifacesForA = interfaces.filter((i) => i.device_id === deviceAId);
  const ifacesForB = interfaces.filter((i) => i.device_id === deviceBId);

  return (
    <div>
      {error && <div className="error-banner">{error}</div>}
      <div className="card">
        <h2>Add link</h2>
        <p className="subtitle">A link is a cable between two interfaces -- e.g. a server NIC and a switch port.</p>
        <form onSubmit={addLink} style={{ flexDirection: "row", flexWrap: "wrap", gap: 8, alignItems: "flex-end" }}>
          <label style={{ minWidth: 140 }}>
            Device A
            <select value={deviceAId} onChange={(e) => { setDeviceAId(e.target.value); setIfaceAId(""); }}>
              <option value="">Select</option>
              {devices.map((d) => (
                <option key={d.id} value={d.id}>{d.name}</option>
              ))}
            </select>
          </label>
          <label style={{ minWidth: 140 }}>
            Interface A
            <select value={ifaceAId} onChange={(e) => setIfaceAId(e.target.value)}>
              <option value="">Select</option>
              {ifacesForA.map((i) => (
                <option key={i.id} value={i.id}>{i.name}{i.alias ? ` (${i.alias})` : ""}</option>
              ))}
            </select>
          </label>
          <label style={{ minWidth: 140 }}>
            Device B
            <select value={deviceBId} onChange={(e) => { setDeviceBId(e.target.value); setIfaceBId(""); }}>
              <option value="">Select</option>
              {devices.map((d) => (
                <option key={d.id} value={d.id}>{d.name}</option>
              ))}
            </select>
          </label>
          <label style={{ minWidth: 140 }}>
            Interface B
            <select value={ifaceBId} onChange={(e) => setIfaceBId(e.target.value)}>
              <option value="">Select</option>
              {ifacesForB.map((i) => (
                <option key={i.id} value={i.id}>{i.name}{i.alias ? ` (${i.alias})` : ""}</option>
              ))}
            </select>
          </label>
          <label style={{ minWidth: 160 }}>
            Notes
            <input value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="optional" />
          </label>
          <button className="primary" type="submit">
            Add link
          </button>
        </form>
      </div>

      <div className="card">
        {links.length === 0 ? (
          <div className="empty">No links documented yet.</div>
        ) : (
          <table>
            <thead>
              <tr>
                <th>Interface A</th>
                <th>Interface B</th>
                <th>Notes</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {links.map((l) => (
                <tr key={l.id}>
                  <td>{l.interface_a.device_name} / {l.interface_a.name}{l.interface_a.alias ? ` (${l.interface_a.alias})` : ""}</td>
                  <td>{l.interface_b.device_name} / {l.interface_b.name}{l.interface_b.alias ? ` (${l.interface_b.alias})` : ""}</td>
                  <td>{l.notes || "—"}</td>
                  <td>
                    <button className="ghost" onClick={() => removeLink(l.id)}>
                      Remove
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}

export function TopologyView() {
  const [subTab, setSubTab] = useState<SubTab>("devices");
  const [devices, setDevices] = useState<Device[]>([]);
  const [vlans, setVlans] = useState<Vlan[]>([]);
  const [interfaces, setInterfaces] = useState<Interface[]>([]);

  function reloadShared() {
    api.listDevices().then(setDevices).catch(() => {});
    api.listVlans().then(setVlans).catch(() => {});
    api.listInterfaces().then(setInterfaces).catch(() => {});
  }

  useEffect(reloadShared, [subTab]);

  return (
    <div>
      <h1>Topology</h1>
      <p className="subtitle">
        Devices, interfaces, VLANs, and the links between them -- vlan_label, IP conventions, and ethernet aliases
        documented once instead of re-derived by hand each time.
      </p>
      <nav className="tabs" style={{ marginBottom: 16 }}>
        <button className={subTab === "devices" ? "active" : ""} onClick={() => setSubTab("devices")}>
          Devices
        </button>
        <button className={subTab === "vlans" ? "active" : ""} onClick={() => setSubTab("vlans")}>
          VLANs
        </button>
        <button className={subTab === "links" ? "active" : ""} onClick={() => setSubTab("links")}>
          Links
        </button>
      </nav>

      {subTab === "devices" && <DevicesPanel vlans={vlans} />}
      {subTab === "vlans" && <VlansPanel vlans={vlans} reload={reloadShared} />}
      {subTab === "links" && <LinksPanel devices={devices} interfaces={interfaces} />}
    </div>
  );
}
