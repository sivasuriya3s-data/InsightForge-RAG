"use client";

import { useEffect, useRef, useState } from "react";
import type { Citation } from "@/lib/api";
import AnswerText from "./AnswerText";

export type Message = {
  id: number;
  role: "user" | "assistant";
  text: string;
  citations: Citation[];
  status: "pending" | "done" | "error";
  cached?: boolean;
};

export default function Chat({
  messages,
  busy,
  requireApproval,
  onRequireApproval,
  onSend,
  onCite,
}: {
  messages: Message[];
  busy: boolean;
  requireApproval: boolean;
  onRequireApproval: (v: boolean) => void;
  onSend: (q: string) => void;
  onCite: (c: Citation) => void;
}) {
  const [text, setText] = useState("");
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages]);

  function submit() {
    const q = text.trim();
    if (!q || busy) return;
    setText("");
    onSend(q);
  }

  return (
    <>
      <div className="messages" role="log" aria-live="polite">
        {messages.length === 0 && (
          <div className="empty">
            <h2>Ask about your documents</h2>
            <p>
              Upload a PDF, DOCX or CSV on the left, then ask a question. Answers cite their sources;
              click a numbered chip to see the exact passage.
            </p>
          </div>
        )}
        {messages.map((m) => (
          <div key={m.id} className={`msg ${m.role}${m.status === "error" ? " error" : ""}`}>
            {m.status === "pending" && !m.text ? (
              "Thinking…"
            ) : m.role === "assistant" ? (
              <AnswerText text={m.text} citations={m.citations} onCite={onCite} />
            ) : (
              m.text
            )}
            {m.cached && <div className="meta">Served from cache</div>}
          </div>
        ))}
        <div ref={end} />
      </div>
      <div className="composer">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            submit();
          }}
        >
          <textarea
            aria-label="Your question"
            value={text}
            rows={1}
            placeholder="Ask a question…"
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                submit();
              }
            }}
          />
          <button type="submit" className="primary" disabled={busy || !text.trim()}>
            {busy ? "Working…" : "Ask"}
          </button>
        </form>
        <div className="opts">
          <label>
            <input
              type="checkbox"
              checked={requireApproval}
              onChange={(e) => onRequireApproval(e.target.checked)}
            />{" "}
            Ask me to approve the answer before it is released
          </label>
        </div>
      </div>
    </>
  );
}
