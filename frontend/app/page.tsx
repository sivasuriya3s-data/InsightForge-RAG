"use client";

import { useCallback, useRef, useState } from "react";
import Chat from "@/components/Chat";
import { Icon } from "@/components/icons";
import Inspector, { type Tab } from "@/components/Inspector";
import Rail from "@/components/Rail";
import StatusPill from "@/components/StatusPill";
import type { Message } from "@/components/types";
import {
  streamQuery,
  streamResume,
  type Citation,
  type StreamHandlers,
} from "@/lib/api";
import { useApiHealth } from "@/lib/useApiHealth";

let nextId = 1;

export default function Home() {
  const health = useApiHealth();
  const [messages, setMessages] = useState<Message[]>([]);
  const [busy, setBusy] = useState(false);
  const [requireApproval, setRequireApproval] = useState(false);
  const [tab, setTab] = useState<Tab>("activity");
  const [inspectorOpen, setInspectorOpen] = useState(false);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [pinnedN, setPinnedN] = useState<number | null>(null);
  const [linkedN, setLinkedN] = useState<number | null>(null);
  const assistantId = useRef(0);

  const patch = useCallback((p: Partial<Message> | ((m: Message) => Partial<Message>)) => {
    setMessages((ms) =>
      ms.map((m) =>
        m.id === assistantId.current ? { ...m, ...(typeof p === "function" ? p(m) : p) } : m,
      ),
    );
  }, []);

  const handlers = useCallback(
    (): StreamHandlers => ({
      onNode: (node) => patch((m) => ({ steps: [...m.steps, { node, at: Date.now() }] })),
      onCacheHit: () => patch({ cached: true }),
      onInterrupt: (review) => patch({ status: "review", review, text: "" }),
      onAnswer: (e) => {
        patch((m) => ({
          text: e.answer || "(empty answer)",
          citations: e.citations,
          route: e.route,
          status: "done",
          cached: m.cached || e.cache_similarity !== undefined,
          review: undefined,
          endedAt: Date.now(),
        }));
        if (e.citations.length > 0) setTab("sources");
      },
      onError: (msg) => patch({ status: "error", text: msg, review: undefined, endedAt: Date.now() }),
    }),
    [patch],
  );

  const send = useCallback(
    async (question: string) => {
      const aid = nextId++;
      assistantId.current = aid;
      setSelectedId(aid);
      setPinnedN(null);
      setTab("activity");
      setBusy(true);
      setMessages((ms) => [
        ...ms,
        { id: nextId++, role: "user", text: question, citations: [], status: "done", steps: [] },
        {
          id: aid,
          role: "assistant",
          text: "",
          citations: [],
          status: "pending",
          question,
          steps: [],
          startedAt: Date.now(),
        },
      ]);
      await streamQuery(question, requireApproval, handlers());
      setBusy(false);
    },
    [handlers, requireApproval],
  );

  async function decide(approved: boolean, feedback: string) {
    const target = messages.find((m) => m.id === assistantId.current);
    if (!target?.review) return;
    const threadId = target.review.thread_id;
    setBusy(true);
    patch({ status: "pending", review: undefined, text: "" });
    await streamResume(threadId, approved, feedback, handlers());
    setBusy(false);
  }

  const activeMsg =
    messages.find((m) => m.id === selectedId) ??
    [...messages].reverse().find((m) => m.role === "assistant");

  function openCitation(messageId: number, c: Citation) {
    setSelectedId(messageId);
    setPinnedN(c.n);
    setTab("sources");
    setInspectorOpen(true);
  }

  function inspect(messageId: number, t: Tab) {
    setSelectedId(messageId);
    setPinnedN(null);
    setTab(t);
    setInspectorOpen(true);
  }

  const questionCount = messages.filter((m) => m.role === "user").length;

  return (
    <div className="shell">
      <Rail requireApproval={requireApproval} onRequireApproval={setRequireApproval} />
      <main className="stage">
        <header className="topbar">
          <h1>
            {questionCount === 0 ? (
              <span>New conversation</span>
            ) : (
              <>
                Conversation <span>· {questionCount} question{questionCount > 1 ? "s" : ""}</span>
              </>
            )}
          </h1>
          <div style={{ display: "flex", gap: 10, alignItems: "center" }}>
            <button type="button" className="btn small insp-toggle" onClick={() => setInspectorOpen(true)}>
              <Icon name="activity" size={16} /> Inspector
            </button>
            <StatusPill health={health} />
          </div>
        </header>
        <Chat
          messages={messages}
          busy={busy}
          offline={health.state === "offline"}
          activeId={activeMsg?.id ?? null}
          linkedN={linkedN ?? pinnedN}
          onSend={send}
          onRetry={(m) => m.question && send(m.question)}
          onCite={openCitation}
          onLink={setLinkedN}
          onInspect={inspect}
          onDecision={decide}
        />
      </main>
      <Inspector
        message={activeMsg}
        tab={tab}
        onTab={setTab}
        pinnedN={pinnedN}
        linkedN={linkedN}
        onPin={setPinnedN}
        onLink={setLinkedN}
        open={inspectorOpen}
        onClose={() => setInspectorOpen(false)}
      />
    </div>
  );
}
