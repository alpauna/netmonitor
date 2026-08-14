import React from "react";
import { AgentStatus } from "../api/client";

export function StatusBadge({ status }: { status: AgentStatus }) {
  const color = status === "online" ? "var(--status-good)" : "var(--status-critical)";
  return (
    <span className="status-label">
      <span className="status-dot" style={{ background: color }} />
      {status}
    </span>
  );
}
