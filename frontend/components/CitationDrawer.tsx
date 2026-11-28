"use client";

import { useEffect } from "react";
import type { Citation } from "@/lib/api";

export function describe(c: Citation): string {
  const bits = [c.filename];
  if (c.page_start != null) {
    bits.push(
      c.page_end != null && c.page_end !== c.page_start
        ? `pages ${c.page_start}-${c.page_end}`
        : `page ${c.page_start}`,
    );
  }
  if (c.section) bits.push(`section "${c.section}"`);
  return bits.join(" · ");
}

export default function CitationDrawer({
  citation,
  onClose,
}: {
  citation: Citation;
  onClose: () => void;
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="overlay" onClick={onClose}>
      <aside
        className="drawer"
        role="dialog"
        aria-modal="true"
        aria-label={`Source ${citation.n}`}
        onClick={(e) => e.stopPropagation()}
      >
        <h3>Source [{citation.n}]</h3>
        <div className="loc">{describe(citation)}</div>
        <pre>{citation.text}</pre>
        <p>
          <button type="button" onClick={onClose} autoFocus>
            Close
          </button>
        </p>
      </aside>
    </div>
  );
}
