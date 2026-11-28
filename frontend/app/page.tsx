"use client";

import { useCallback, useRef, useState } from "react";
import ApprovalModal from "@/components/ApprovalModal";
import Chat, { type Message } from "@/components/Chat";
import CitationDrawer from "@/components/CitationDrawer";
import TraceSidebar from "@/components/TraceSidebar";
import UploadPanel from "@/components/UploadPanel";
import {
  streamQuery,
  streamResume,
  type Citation,
  type InterruptEvent,
  type StreamHandlers,
} from "@/lib/api";

let nextId = 1;

export default function Home() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [steps, setSteps] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [cacheHit, setCacheHit] = useState(false);
  const [requireApproval, setRequireApproval] = useState(false);
  const [citation, setCitation] = useState<Citation | null>(null);
  const [pending, setPending] = useState<InterruptEvent | null>(null);
  const assistantId = useRef(0);

  const patchAssistant = useCallback((p: Partial<Message>) => {
    setMessages((ms) => ms.map((m) => (m.id === assistantId.current ? { ...m, ...p } : m)));
  }, []);

  const handlers = useCallback(
    (): StreamHandlers => ({
      onNode: (n) => setSteps((s) => [...s, n]),
      onCacheHit: () => setCacheHit(true),
      onInterrupt: (e) => {
        setPending(e);
        patchAssistant({ text: "Waiting for your approval of the report…" });
      },
      onAnswer: (e) => {
        setPending(null);
        patchAssistant({
          text: e.answer || "(empty answer)",
          citations: e.citations,
          status: "done",
          cached: e.cache_similarity !== undefined,
        });
      },
      onError: (msg) => {
        setPending(null);
        patchAssistant({ text: msg, status: "error" });
      },
    }),
    [patchAssistant],
  );

  async function send(question: string) {
    const aid = nextId++;
    assistantId.current = aid;
    setSteps([]);
    setCacheHit(false);
    setBusy(true);
    setMessages((ms) => [
      ...ms,
      { id: nextId++, role: "user", text: question, citations: [], status: "done" },
      { id: aid, role: "assistant", text: "", citations: [], status: "pending" },
    ]);
    await streamQuery(question, requireApproval, handlers());
    setBusy(false);
  }

  async function decide(approved: boolean, feedback: string) {
    if (!pending) return;
    setBusy(true);
    if (!approved) setSteps([]);
    const threadId = pending.thread_id;
    setPending(null); // closed while the resumed run streams; a new interrupt reopens it
    await streamResume(threadId, approved, feedback, handlers());
    setBusy(false);
  }

  return (
    <div className="app">
      <aside className="side">
        <div className="brand">InsightForge</div>
        <UploadPanel />
      </aside>
      <main className="main">
        <Chat
          messages={messages}
          busy={busy}
          requireApproval={requireApproval}
          onRequireApproval={setRequireApproval}
          onSend={send}
          onCite={setCitation}
        />
      </main>
      <aside className="side right">
        <TraceSidebar steps={steps} running={busy} cacheHit={cacheHit} />
      </aside>
      {citation && <CitationDrawer citation={citation} onClose={() => setCitation(null)} />}
      {pending && <ApprovalModal pending={pending} busy={busy} onDecision={decide} />}
    </div>
  );
}
