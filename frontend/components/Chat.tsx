"use client";

import { useEffect, useRef, useState } from "react";
import type { Citation } from "@/lib/api";
import AnswerText from "./AnswerText";
import { Icon } from "./icons";
import ReviewCard from "./ReviewCard";
import { ROUTE_LABEL, STEP_INFO, seconds, type Message } from "./types";

const STARTERS = [
  { q: "Summarise the key findings across my documents", hint: "A direct, cited answer" },
  { q: "Compare the main points of the uploaded files", hint: "Multi-step research across sources" },
  { q: "Write a report on the main risks and open questions", hint: "Long output, so you review it before release" },
];

export default function Chat({
  messages,
  busy,
  offline,
  activeId,
  linkedN,
  onSend,
  onRetry,
  onCite,
  onLink,
  onInspect,
  onDecision,
}: {
  messages: Message[];
  busy: boolean;
  offline: boolean;
  activeId: number | null;
  linkedN: number | null;
  onSend: (q: string) => void;
  onRetry: (m: Message) => void;
  onCite: (messageId: number, c: Citation) => void;
  onLink: (n: number | null) => void;
  onInspect: (messageId: number, tab: "activity" | "sources") => void;
  onDecision: (approved: boolean, feedback: string) => void;
}) {
  const [text, setText] = useState("");
  const end = useRef<HTMLDivElement>(null);
  const area = useRef<HTMLTextAreaElement>(null);
  const reviewing = messages.some((m) => m.status === "review");
  const locked = busy || reviewing || offline;

  const reviewEl = useRef<HTMLDivElement>(null);

  useEffect(() => {
    // A long report must show its heading and its decision buttons, so anchor to its start.
    const target = reviewing ? reviewEl.current : end.current;
    target?.scrollIntoView({ behavior: "smooth", block: reviewing ? "start" : "end" });
  }, [messages, reviewing]);

  useEffect(() => {
    const el = area.current;
    if (el) {
      el.style.height = "auto";
      el.style.height = `${Math.min(el.scrollHeight, 168)}px`;
    }
  }, [text]);

  function submit() {
    const q = text.trim();
    if (!q || locked) return;
    setText("");
    onSend(q);
  }

  return (
    <>
      <div className="thread" role="log" aria-live="polite" aria-label="Conversation">
        <div className="thread-in">
          {messages.length === 0 && (
            <div className="empty">
              <h2>
                Ask your documents. <em>See the work.</em>
              </h2>
              <p>
                Every answer is cited to the passage it came from, checked by a second pass, and the
                agent&apos;s steps stay visible. Add files in the library, then ask.
              </p>
              <div className="prompts">
                {STARTERS.map((s) => (
                  <button key={s.q} type="button" className="prompt" disabled={locked} onClick={() => onSend(s.q)}>
                    <span>
                      {s.q}
                      <small>{s.hint}</small>
                    </span>
                    <Icon name="send" size={16} />
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((m) =>
            m.role === "user" ? (
              <div key={m.id} className="q turn">
                {m.text}
              </div>
            ) : (
              <div key={m.id} className="a-wrap turn">
                {m.status === "pending" && (
                  <>
                    <div className="live" aria-live="polite">
                      <span className="led" aria-hidden="true" />
                      {m.steps.length
                        ? (STEP_INFO[m.steps[m.steps.length - 1].node]?.label ?? "Working") + "…"
                        : "Starting…"}
                    </div>
                    <div className="skel" aria-hidden="true">
                      <i style={{ width: "92%" }} />
                      <i style={{ width: "78%" }} />
                      <i style={{ width: "64%" }} />
                    </div>
                  </>
                )}
                {m.status === "review" && m.review && (
                  <div ref={reviewEl}>
                    <ReviewCard review={m.review} busy={busy} onDecision={onDecision} />
                  </div>
                )}
                {m.status === "error" && (
                  <div className="a err" role="alert">
                    <span>{m.text}</span>
                    {m.question && (
                      <button type="button" className="btn small" disabled={locked} onClick={() => onRetry(m)}>
                        <Icon name="refresh" size={15} /> Try again
                      </button>
                    )}
                  </div>
                )}
                {m.status === "done" && (
                  <>
                    <div className="a">
                      <AnswerText
                        text={m.text}
                        citations={m.citations}
                        linkedN={activeId === m.id ? linkedN : null}
                        onCite={(c) => onCite(m.id, c)}
                        onLink={onLink}
                      />
                    </div>
                    <div className="meta">
                      {m.citations.length > 0 && (
                        <button
                          type="button"
                          className="chip btn-like"
                          onClick={() => onInspect(m.id, "sources")}
                        >
                          <Icon name="sources" size={14} /> {m.citations.length} source
                          {m.citations.length > 1 ? "s" : ""}
                        </button>
                      )}
                      {m.steps.length > 0 && (
                        <button
                          type="button"
                          className="chip btn-like"
                          onClick={() => onInspect(m.id, "activity")}
                        >
                          <Icon name="activity" size={14} /> {m.steps.length} steps
                          {m.startedAt && m.endedAt ? ` · ${seconds(m.endedAt - m.startedAt)}` : ""}
                        </button>
                      )}
                      {m.cached && (
                        <span className="chip on">
                          <Icon name="bolt" size={14} /> From cache
                        </span>
                      )}
                      {m.route && ROUTE_LABEL[m.route] && <span className="chip">{ROUTE_LABEL[m.route]}</span>}
                    </div>
                  </>
                )}
              </div>
            ),
          )}
          <div ref={end} />
        </div>
      </div>

      <div className="composer">
        <div className="composer-in">
          <div className="field">
            <textarea
              ref={area}
              aria-label="Your question"
              value={text}
              rows={1}
              placeholder={reviewing ? "Decide on the report above to continue" : "Ask a question about your documents"}
              disabled={reviewing || offline}
              onChange={(e) => setText(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  submit();
                }
              }}
            />
            <button type="button" className="btn primary send" disabled={locked || !text.trim()} onClick={submit}>
              <Icon name="send" size={16} /> {busy ? "Working" : "Ask"}
            </button>
          </div>
          <div className="hint">
            {offline ? (
              <span className="warn">The API is unreachable, so questions are paused until it reconnects.</span>
            ) : (
              <span>Enter to send, Shift+Enter for a new line</span>
            )}
          </div>
        </div>
      </div>
    </>
  );
}
