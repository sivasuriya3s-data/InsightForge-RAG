"use client";

import { useState } from "react";
import type { InterruptEvent } from "@/lib/api";
import { Icon } from "./icons";

export default function ReviewCard({
  review,
  busy,
  onDecision,
}: {
  review: InterruptEvent;
  busy: boolean;
  onDecision: (approved: boolean, feedback: string) => void;
}) {
  const [feedback, setFeedback] = useState("");
  const words = review.answer.trim().split(/\s+/).filter(Boolean).length;
  return (
    <section className="review" aria-labelledby="rev-h">
      <header>
        <Icon name="pause" size={20} />
        <div>
          <h3 id="rev-h">Review required before release</h3>
          <p>
            The agent paused on a {words}-word report
            {review.citations.length > 0 && ` citing ${review.citations.length} source(s)`}. Nothing
            is released until you decide.
          </p>
        </div>
      </header>
      <div className="report" tabIndex={0} aria-label="Report draft">
        {review.answer}
      </div>
      <label htmlFor="rev-fb">Changes you want (required to request a revision)</label>
      <textarea
        id="rev-fb"
        value={feedback}
        onChange={(e) => setFeedback(e.target.value)}
        placeholder="For example: add a section on risks, and shorten the summary"
        disabled={busy}
      />
      <div className="actions">
        <button
          type="button"
          className="btn"
          disabled={busy || !feedback.trim()}
          onClick={() => onDecision(false, feedback.trim())}
        >
          <Icon name="refresh" size={16} /> Request changes
        </button>
        <button type="button" className="btn primary" disabled={busy} onClick={() => onDecision(true, "")}>
          <Icon name="check" size={16} /> {busy ? "Working…" : "Approve and release"}
        </button>
      </div>
    </section>
  );
}
