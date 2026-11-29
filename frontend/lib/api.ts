import { parseSSE } from "./sse.ts";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type Citation = {
  n: number;
  doc_id: string;
  filename: string;
  page_start: number | null;
  page_end: number | null;
  section: string | null;
  text: string;
};

export type IngestResult = {
  doc_id: string;
  filename: string;
  n_chunks: number;
  n_dropped: number;
  n_pii_masked: number;
  duplicate?: boolean;
};

export type AnswerEvent = {
  thread_id: string;
  answer: string;
  citations: Citation[];
  route?: string | null;
  cache_similarity?: number;
};

export type InterruptEvent = {
  thread_id: string;
  type: string;
  answer: string;
  citations: Citation[];
};

export type StreamHandlers = {
  onThread?: (threadId: string) => void;
  onNode?: (node: string) => void;
  onCacheHit?: (similarity: number | null) => void;
  onInterrupt?: (e: InterruptEvent) => void;
  onAnswer?: (e: AnswerEvent) => void;
  onError?: (message: string) => void;
};

/** Upload with progress (fetch has no upload progress events, so use XHR). */
export function uploadDocument(
  file: File,
  onProgress: (pct: number) => void,
): Promise<IngestResult> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_URL}/ingest`);
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) onProgress(Math.round((e.loaded / e.total) * 90));
    };
    xhr.onload = () => {
      let body: { detail?: string } & Partial<IngestResult> = {};
      try {
        body = JSON.parse(xhr.responseText);
      } catch {
        /* non-JSON error body */
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        onProgress(100);
        resolve(body as IngestResult);
      } else {
        reject(new Error(body.detail ?? `Upload failed (${xhr.status})`));
      }
    };
    xhr.onerror = () => reject(new Error("Network error: is the backend running?"));
    xhr.timeout = 15 * 60 * 1000; // parsing a large PDF on CPU is slow, but not unbounded
    xhr.ontimeout = () =>
      reject(new Error("Indexing took too long or the server restarted. Please upload again."));
    const form = new FormData();
    form.append("file", file);
    xhr.send(form);
  });
}

async function consume(res: Response, h: StreamHandlers): Promise<void> {
  if (!res.ok || !res.body) {
    let detail = `Request failed (${res.status})`;
    try {
      detail = ((await res.json()) as { detail?: string }).detail ?? detail;
    } catch {
      /* keep default */
    }
    h.onError?.(detail);
    return;
  }
  for await (const { event, data } of parseSSE(res.body)) {
    const d = data as Record<string, unknown>;
    if (event === "thread") h.onThread?.(d.thread_id as string);
    else if (event === "node") h.onNode?.(d.node as string);
    else if (event === "cache_hit") h.onCacheHit?.((d.similarity as number) ?? null);
    else if (event === "interrupt") h.onInterrupt?.(d as unknown as InterruptEvent);
    else if (event === "answer") h.onAnswer?.(d as unknown as AnswerEvent);
    else if (event === "error") h.onError?.((d.message as string) ?? "Agent error");
  }
}

async function post(path: string, body: unknown, signal?: AbortSignal): Promise<Response> {
  return fetch(`${API_URL}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
}

export async function streamQuery(
  question: string,
  requireApproval: boolean,
  h: StreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  try {
    await consume(await post("/query", { question, require_approval: requireApproval }, signal), h);
  } catch (e) {
    if ((e as Error).name !== "AbortError") h.onError?.((e as Error).message);
  }
}

export async function streamResume(
  threadId: string,
  approved: boolean,
  feedback: string,
  h: StreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  try {
    const path = `/query/${encodeURIComponent(threadId)}/resume`;
    await consume(await post(path, { approved, feedback }, signal), h);
  } catch (e) {
    if ((e as Error).name !== "AbortError") h.onError?.((e as Error).message);
  }
}

export type DepCheck = { name: string; ok: boolean; latency_ms: number; detail: string };
export type DepsReport = { status: "ok" | "degraded"; checks: DepCheck[] };

async function getJson<T>(path: string, ms: number): Promise<T> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), ms);
  try {
    const res = await fetch(`${API_URL}${path}`, { signal: ctrl.signal, cache: "no-store" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return (await res.json()) as T;
  } finally {
    clearTimeout(timer);
  }
}

export const fetchHealth = () => getJson<{ status: string; version: string }>("/health", 8000);
export const fetchDeps = () => getJson<DepsReport>("/health/deps", 15000);
