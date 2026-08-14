import React, { createContext, useContext, useEffect, useRef } from "react";

export interface DashboardMessage {
  type: "agent_status" | "test_updated" | "ping_result";
  payload: any;
}

type Listener = (msg: DashboardMessage) => void;

const SocketContext = createContext<{ subscribe: (fn: Listener) => () => void } | null>(null);

export function DashboardSocketProvider({ children }: { children: React.ReactNode }) {
  const listenersRef = useRef<Set<Listener>>(new Set());

  useEffect(() => {
    let ws: WebSocket | null = null;
    let closed = false;
    let retryDelay = 1000;

    function connect() {
      const scheme = window.location.protocol === "https:" ? "wss" : "ws";
      ws = new WebSocket(`${scheme}://${window.location.host}/ws/dashboard`);
      ws.onopen = () => {
        retryDelay = 1000;
      };
      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data) as DashboardMessage;
          listenersRef.current.forEach((fn) => fn(msg));
        } catch {
          // ignore malformed frames
        }
      };
      ws.onclose = () => {
        if (closed) return;
        setTimeout(connect, retryDelay);
        retryDelay = Math.min(retryDelay * 2, 15000);
      };
    }

    connect();
    return () => {
      closed = true;
      ws?.close();
    };
  }, []);

  const subscribe = (fn: Listener) => {
    listenersRef.current.add(fn);
    return () => listenersRef.current.delete(fn);
  };

  return <SocketContext.Provider value={{ subscribe }}>{children}</SocketContext.Provider>;
}

export function useDashboardMessages(onMessage: Listener) {
  const ctx = useContext(SocketContext);
  const handlerRef = useRef(onMessage);
  handlerRef.current = onMessage;

  useEffect(() => {
    if (!ctx) return;
    return ctx.subscribe((msg) => handlerRef.current(msg));
  }, [ctx]);
}
