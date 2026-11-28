"use client";

import { useState } from "react";
import type { InterruptEvent } from "@/lib/api";

export default function ApprovalModal({
  pending,
  busy,
  onDecision,
}: {
  pending: InterruptEvent;
  busy: boolean;
  onDecision: (approved: boolean, feedback: string) => void;
}) {
  const [feedback, setFeedback] = useState("");
  return (
    <div className="overlay">
      <div className="modal" role="dialog" aria-modal="true" aria-labelledby="approve-title">
        <h3 id="approve-title">Review report before it is released</h3>
        <div className="hint">
          This is a long report, so the agent paused. Approve it, or ask for changes.
          {pending.citations.length > 0 && ` Cites ${pending.citations.length} source(s).`}
        </div>
        <div className="report">{pending.answer}</div>
        <label htmlFor="fb" className="hint">
          Requested changes (needed to reject)
        </label>
        <textarea
          id="fb"
          value={feedback}
          onChange={(e) => setFeedback(e.target.value)}
          placeholder="e.g. add a section on risks, shorten the summary"
          disabled={busy}
        />
        <div className="actions">
          <button
            type="button"
            className="danger"
            disabled={busy || !feedback.trim()}
            onClick={() => onDecision(false, feedback.trim())}
          >
            Request changes
          </button>
          <button type="button" className="primary" disabled={busy} onClick={() => onDecision(true, "")}>
            {busy ? "Working…" : "Approve"}
          </button>
        </div>
      </div>
    </div>
  );
}
