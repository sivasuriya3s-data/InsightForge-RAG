import type { Citation, InterruptEvent } from "@/lib/api";

export type Step = { node: string; at: number };

export type Message = {
  id: number;
  role: "user" | "assistant";
  text: string;
  citations: Citation[];
  status: "pending" | "review" | "done" | "error";
  question?: string;
  cached?: boolean;
  route?: string | null;
  steps: Step[];
  startedAt?: number;
  endedAt?: number;
  review?: InterruptEvent;
};

export const STEP_INFO: Record<string, { label: string; why: string }> = {
  router: { label: "Classify question", why: "Decides how to approach it" },
  rewriter: { label: "Rewrite query", why: "Expands the search for better recall" },
  retriever: { label: "Search documents", why: "Dense and sparse search, then rerank" },
  grader: { label: "Grade relevance", why: "Checks the passages can answer it" },
  bump_retry: { label: "Retry search", why: "Results were weak, so it tries again" },
  web_search: { label: "Web search fallback", why: "Documents did not cover it" },
  sql_agent: { label: "Run SQL analysis", why: "Read-only query over your CSV tables" },
  writer: { label: "Write answer", why: "Drafts with inline citations" },
  critic: { label: "Fact-check answer", why: "Verifies each claim against the sources" },
  approval: { label: "Approval gate", why: "Long reports wait for a human" },
  refuse: { label: "Out of scope", why: "This is not about your documents" },
};

export const ROUTE_LABEL: Record<string, string> = {
  simple_qa: "Direct answer",
  research: "Research",
  sql: "Data analysis",
  out_of_scope: "Out of scope",
};

export function seconds(ms: number): string {
  return `${(ms / 1000).toFixed(1)}s`;
}
