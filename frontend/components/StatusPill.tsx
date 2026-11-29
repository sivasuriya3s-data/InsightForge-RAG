"use client";

import { useEffect, useRef, useState } from "react";
import type { ApiHealth } from "@/lib/useApiHealth";
import { Icon } from "./icons";

const NAMES: Record<string, string> = {
  postgres: "Postgres",
  qdrant: "Qdrant",
  valkey: "Valkey",
  ollama: "Ollama",
  searxng: "SearXNG",
  langfuse: "Langfuse",
};

export default function StatusPill({ health }: { health: ApiHealth }) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const { state, deps, failing } = health;
  const kind =
    state === "checking" ? "checking" : state === "offline" ? "offline" : failing.length ? "warn" : "online";
  const [text, short] =
    state === "checking"
      ? ["Connecting", "Connecting"]
      : state === "offline"
        ? ["API offline", "Offline"]
        : failing.length
          ? [`${failing.length} service${failing.length > 1 ? "s" : ""} down`, `${failing.length} down`]
          : deps
            ? ["All services connected", "Connected"]
            : ["API connected", "Connected"];

  return (
    <div className="status" ref={root}>
      <button
        type="button"
        className={`pill ${kind}`}
        aria-expanded={open}
        aria-haspopup="true"
        onClick={() => {
          if (!open) health.refresh();
          setOpen(!open);
        }}
      >
        <span className="led" aria-hidden="true" />
        <span className="long">{text}</span>
        <span className="short">{short}</span>
        <Icon name="chevron" size={14} />
      </button>
      {open && (
        <div className="popover" role="region" aria-label="Service status">
          <h3>Backend connectivity</h3>
          {state === "offline" ? (
            <p className="lead">
              The API did not respond. Start the stack with <code>docker compose up -d</code>; this
              page reconnects on its own.
            </p>
          ) : (
            <p className="lead">Live checks from the API to each service it depends on.</p>
          )}
          {deps?.map((d) => (
            <div key={d.name} className={`dep${d.ok ? "" : " bad"}`}>
              <span className="led" aria-hidden="true" />
              <b>{NAMES[d.name] ?? d.name}</b>
              <span className="ms">{d.latency_ms} ms</span>
              <span className="why">
                <span className="sr-only">{d.ok ? "Connected. " : "Not connected. "}</span>
                {d.detail}
              </span>
            </div>
          ))}
          {state !== "offline" && !deps && <p className="lead">Checking services…</p>}
        </div>
      )}
    </div>
  );
}
