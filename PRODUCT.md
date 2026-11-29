# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users
Primary (confirmed): reviewers and evaluators of an agentic RAG portfolio project. They open the
app to judge whether the system really retrieves, verifies, and cites, so the agent's work must be
legible at a glance. Secondary (inferred from the product's function): analysts who upload their
own PDF, DOCX and CSV files and need to check every claim against its source passage.

## Product Purpose
InsightForge lets a user upload documents and ask complex questions. A LangGraph multi-agent
system routes, rewrites, retrieves, grades, writes with inline citations, fact-checks its own
answer, and pauses for human approval before releasing long reports. Success is a trustworthy
cited answer the user can verify in one click, with the agent's steps visible.

## Positioning
Unlike a black-box chat over documents, every answer shows its working: the agent steps that ran,
the exact source passage behind each citation, a self-critique pass, a human approval gate for long
reports, and an all-open-source, fully local stack with no paid APIs.

## Operating Context
Runs locally via docker compose (Next.js frontend on 3002, FastAPI on 8000). Answers stream over
SSE as agent-node events then a final answer. Long reports and queries marked "require approval"
interrupt the run until the user approves or requests changes. Web fonts may load from CDNs
(confirmed); the rest of the stack is local.

## Capabilities and Constraints
- Upload PDF, DOCX, CSV with progress; server reports chunks indexed, PII masked, suspicious chunks dropped.
- Streaming query with node-level progress events, cache-hit event, interrupt event, answer event
  (text plus citations with filename, page, section, passage), error event.
- Prompt-injection attempts are rejected with a 400 before any model runs.
- Frontend stack is fixed: Next.js 16 App Router, React 19, TypeScript. Single page.
- Answers arrive as one event, not token-by-token (stated limitation).

## Evidence on Hand
No real customers, benchmarks or evaluation numbers exist yet (docs/results.md says "not yet
run"); the UI must not display invented metrics or claims.

## Product Principles
- Show the work: process and provenance are first-class, not hidden behind the answer.
- Verify in one click: any claim can be traced to its passage without losing context.
- Humans stay in the loop where it matters, and the interruption is unmistakable.
- Honest states: empty, loading, blocked and failed states say what happened and what to do next.
