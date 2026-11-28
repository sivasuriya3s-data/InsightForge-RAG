const LABELS: Record<string, string> = {
  router: "Classify question",
  rewriter: "Rewrite query",
  retriever: "Search documents",
  grader: "Grade relevance",
  bump_retry: "Retry search",
  web_search: "Web search fallback",
  sql_agent: "Run SQL analysis",
  writer: "Write answer",
  critic: "Fact-check answer",
  approval: "Approval gate",
  refuse: "Out of scope",
};

export default function TraceSidebar({
  steps,
  running,
  cacheHit,
}: {
  steps: string[];
  running: boolean;
  cacheHit: boolean;
}) {
  return (
    <section aria-label="Agent trace" aria-live="polite">
      <h2>Agent trace</h2>
      {cacheHit && <p className="hint">Answered from the semantic cache, so no agent steps ran.</p>}
      {!cacheHit && steps.length === 0 && (
        <p className="hint">Steps appear here as the agent works on your question.</p>
      )}
      <ol className="trace">
        {steps.map((s, i) => {
          const active = running && i === steps.length - 1;
          return (
            <li key={i} className={active ? "active" : undefined}>
              <span className="dot" aria-hidden="true" />
              <span>{LABELS[s] ?? s}</span>
              {active && <span className="sr-only"> (latest)</span>}
            </li>
          );
        })}
      </ol>
    </section>
  );
}
