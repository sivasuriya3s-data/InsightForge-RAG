import type { Citation } from "@/lib/api";

/** Render answer text, turning [n] markers into clickable citation chips. */
export default function AnswerText({
  text,
  citations,
  onCite,
}: {
  text: string;
  citations: Citation[];
  onCite: (c: Citation) => void;
}) {
  const byN = new Map(citations.map((c) => [c.n, c]));
  const parts = text.split(/(\[\d+\])/g);
  return (
    <>
      {parts.map((p, i) => {
        const m = /^\[(\d+)\]$/.exec(p);
        const c = m ? byN.get(Number(m[1])) : undefined;
        if (!c) return <span key={i}>{p}</span>;
        return (
          <button
            key={i}
            type="button"
            className="cite"
            title={`${c.filename}${c.page_start ? `, p.${c.page_start}` : ""}`}
            onClick={() => onCite(c)}
          >
            {c.n}
          </button>
        );
      })}
    </>
  );
}
