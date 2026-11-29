import type { Citation } from "@/lib/api";

/** Answer prose with [n] markers drawn as benchmark chips linked to the Sources panel. */
export default function AnswerText({
  text,
  citations,
  linkedN,
  onCite,
  onLink,
}: {
  text: string;
  citations: Citation[];
  linkedN: number | null;
  onCite: (c: Citation) => void;
  onLink: (n: number | null) => void;
}) {
  const byN = new Map(citations.map((c) => [c.n, c]));
  return (
    <>
      {text.split(/(\[\d+\])/g).map((p, i) => {
        const m = /^\[(\d+)\]$/.exec(p);
        const c = m ? byN.get(Number(m[1])) : undefined;
        if (!c) return <span key={i}>{p}</span>;
        return (
          <button
            key={i}
            type="button"
            className={`cite${linkedN === c.n ? " on" : ""}`}
            aria-label={`Source ${c.n}: ${c.filename}${c.page_start ? `, page ${c.page_start}` : ""}`}
            onClick={() => onCite(c)}
            onMouseEnter={() => onLink(c.n)}
            onMouseLeave={() => onLink(null)}
            onFocus={() => onLink(c.n)}
            onBlur={() => onLink(null)}
          >
            {c.n}
          </button>
        );
      })}
    </>
  );
}
