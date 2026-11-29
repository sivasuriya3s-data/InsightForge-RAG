"use client";

import { useEffect, useRef } from "react";
import { Icon } from "./icons";
import { STEP_INFO, seconds, type Message } from "./types";

export type Tab = "activity" | "sources";

export default function Inspector({
  message,
  tab,
  onTab,
  pinnedN,
  linkedN,
  onPin,
  onLink,
  open,
  onClose,
}: {
  message: Message | undefined;
  tab: Tab;
  onTab: (t: Tab) => void;
  pinnedN: number | null;
  linkedN: number | null;
  onPin: (n: number | null) => void;
  onLink: (n: number | null) => void;
  open: boolean;
  onClose: () => void;
}) {
  const cards = useRef<Map<number, HTMLLIElement>>(new Map());
  const citations = message?.citations ?? [];
  const live = message?.status === "pending";

  useEffect(() => {
    if (tab === "sources" && pinnedN != null) {
      cards.current.get(pinnedN)?.scrollIntoView({ block: "nearest", behavior: "smooth" });
    }
  }, [pinnedN, tab, message?.id]);

  return (
    <aside className={`inspector${open ? " open" : ""}`} aria-label="Inspector">
      <div className="tabs" role="tablist" aria-label="Inspector views">
        <button
          type="button"
          role="tab"
          id="tab-activity"
          aria-selected={tab === "activity"}
          aria-controls="panel-activity"
          className="tab"
          onClick={() => onTab("activity")}
        >
          <Icon name="activity" size={16} /> Activity
        </button>
        <button
          type="button"
          role="tab"
          id="tab-sources"
          aria-selected={tab === "sources"}
          aria-controls="panel-sources"
          className="tab"
          onClick={() => onTab("sources")}
        >
          <Icon name="sources" size={16} /> Sources
          {citations.length > 0 && <span className="count">{citations.length}</span>}
        </button>
        <button type="button" className="btn quiet small insp-toggle" style={{ marginLeft: "auto", marginBottom: 7 }} onClick={onClose}>
          <Icon name="x" size={16} /> Close
        </button>
      </div>

      {tab === "activity" && (
        <div className="panel" role="tabpanel" id="panel-activity" aria-labelledby="tab-activity">
          {!message || message.steps.length === 0 ? (
            <div className="panel-empty">
              <strong>Nothing has run yet</strong>
              Ask a question and each step the agent takes appears here as it happens, with timing.
            </div>
          ) : (
            <ol className="timeline">
              {message.steps.map((s, i) => {
                const info = STEP_INFO[s.node] ?? { label: s.node, why: "" };
                const active = live && i === message.steps.length - 1;
                return (
                  <li key={i} className={`step${active ? " active" : ""}`}>
                    <span className="dot">
                      <Icon name={active ? "activity" : "check"} size={13} />
                    </span>
                    <span className="lbl">{info.label}</span>
                    <span className="t">+{seconds(s.at - (message.startedAt ?? s.at))}</span>
                    {info.why && <span className="why">{info.why}</span>}
                  </li>
                );
              })}
              {message.status === "done" && message.endedAt && message.startedAt && (
                <li className="step">
                  <span className="dot">
                    <Icon name="check" size={13} />
                  </span>
                  <span className="lbl">Answer ready</span>
                  <span className="t">{seconds(message.endedAt - message.startedAt)}</span>
                </li>
              )}
              {message.status === "review" && (
                <li className="step active">
                  <span className="dot">
                    <Icon name="pause" size={13} />
                  </span>
                  <span className="lbl">Waiting for your review</span>
                </li>
              )}
            </ol>
          )}
          {message?.cached && (
            <div className="panel-empty">
              <strong>Served from the semantic cache</strong>
              A similar question was answered before, so no agent steps ran.
            </div>
          )}
        </div>
      )}

      {tab === "sources" && (
        <div className="panel" role="tabpanel" id="panel-sources" aria-labelledby="tab-sources">
          {citations.length === 0 ? (
            <div className="panel-empty">
              <strong>No sources for this answer</strong>
              When an answer cites documents, each cited passage appears here. Click a numbered mark
              in the answer to jump to it.
            </div>
          ) : (
            <ul className="sources">
              {citations.map((c) => {
                const on = pinnedN === c.n || linkedN === c.n;
                return (
                  <li
                    key={c.n}
                    ref={(el) => {
                      if (el) cards.current.set(c.n, el);
                      else cards.current.delete(c.n);
                    }}
                    className={`src${on ? " on" : ""}${pinnedN === c.n ? " open" : ""}`}
                    onMouseEnter={() => onLink(c.n)}
                    onMouseLeave={() => onLink(null)}
                  >
                    <div className="src-head">
                      <span className="n">{c.n}</span>
                      <div>
                        <b title={c.filename}>{c.filename}</b>
                        <span>
                          {c.page_start != null
                            ? c.page_end != null && c.page_end !== c.page_start
                              ? `Pages ${c.page_start}-${c.page_end}`
                              : `Page ${c.page_start}`
                            : "No page"}
                          {c.section ? ` · ${c.section}` : ""}
                        </span>
                      </div>
                    </div>
                    <pre className="passage">{c.text}</pre>
                    <button
                      type="button"
                      className="btn quiet small more"
                      aria-pressed={pinnedN === c.n}
                      onClick={() => onPin(pinnedN === c.n ? null : c.n)}
                    >
                      {pinnedN === c.n ? "Collapse passage" : "Show full passage"}
                    </button>
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}
    </aside>
  );
}
