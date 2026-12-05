"use client";

import { FormEvent, useRef, useState } from "react";
import { streamAsk } from "@/lib/ask-stream";
import type { Citation } from "@/lib/api-client";

interface DisplayMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  evidenceNote?: string;
  citations?: Citation[];
  pending?: boolean;
  error?: string;
}

export default function AskPage() {
  const [messages, setMessages] = useState<DisplayMessage[]>([]);
  const [question, setQuestion] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [activeCitation, setActiveCitation] = useState<Citation | null>(null);
  const counter = useRef(0);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    const q = question.trim();
    if (!q || isStreaming) return;

    const userMsg: DisplayMessage = { id: `local-${counter.current++}`, role: "user", content: q };
    const assistantId = `local-${counter.current++}`;
    const assistantMsg: DisplayMessage = { id: assistantId, role: "assistant", content: "", pending: true };
    setMessages((prev) => [...prev, userMsg, assistantMsg]);
    setQuestion("");
    setIsStreaming(true);

    await streamAsk(q, conversationId, {
      onConversation: (id) => setConversationId(id),
      onDelta: (text) => {
        setMessages((prev) =>
          prev.map((m) => (m.id === assistantId ? { ...m, content: m.content + text } : m))
        );
      },
      onDone: (evidenceNote, citations) => {
        setMessages((prev) =>
          prev.map((m) => (m.id === assistantId ? { ...m, pending: false, evidenceNote, citations } : m))
        );
        setIsStreaming(false);
      },
      onError: (message) => {
        setMessages((prev) =>
          prev.map((m) => (m.id === assistantId ? { ...m, pending: false, error: message } : m))
        );
        setIsStreaming(false);
      },
    });
  }

  return (
    <div className="flex h-[calc(100vh-7rem)] flex-col">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Ask WorkLoom</h1>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">
          Answers are grounded in your company's indexed documents, with citations to the source.
        </p>
      </div>

      <div className="mt-4 flex-1 overflow-y-auto rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 shadow-subtle">
        {messages.length === 0 ? (
          <div className="flex h-full flex-col items-center justify-center text-center text-sm text-[var(--text-muted)]">
            <p>Ask a question about company policy, process, or documentation.</p>
            <p className="mt-1">If nothing relevant is indexed yet, WorkLoom will say so rather than guess.</p>
          </div>
        ) : (
          <div className="space-y-5">
            {messages.map((m) => (
              <MessageBubble key={m.id} message={m} onOpenCitation={setActiveCitation} />
            ))}
          </div>
        )}
      </div>

      <form onSubmit={handleSubmit} className="mt-4 flex gap-2">
        <input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask a question…"
          disabled={isStreaming}
          className="flex-1 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-4 py-2.5 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)] disabled:opacity-60"
        />
        <button
          disabled={isStreaming || !question.trim()}
          className="rounded-xl bg-[var(--accent-indigo)] px-5 py-2.5 text-sm font-medium text-white hover:bg-[var(--accent-indigo-hover)] disabled:opacity-60"
        >
          {isStreaming ? "Thinking…" : "Ask"}
        </button>
      </form>

      {activeCitation && <CitationModal citation={activeCitation} onClose={() => setActiveCitation(null)} />}
    </div>
  );
}

function MessageBubble({ message, onOpenCitation }: { message: DisplayMessage; onOpenCitation: (c: Citation) => void }) {
  const isUser = message.role === "user";
  return (
    <div className={`flex ${isUser ? "justify-end" : "justify-start"}`}>
      <div className={`max-w-2xl rounded-2xl px-4 py-3 text-sm ${isUser ? "bg-[var(--accent-indigo)] text-white" : "bg-[var(--bg-sunken)] text-[var(--text-primary)]"}`}>
        <p className="whitespace-pre-wrap">
          {message.content}
          {message.pending && !message.content && <span className="text-[var(--text-muted)]">Thinking…</span>}
        </p>

        {message.error && <p className="mt-2 text-xs text-red-500">{message.error}</p>}

        {!isUser && message.evidenceNote && (
          <p className="mt-2 text-xs italic text-[var(--text-muted)]">{message.evidenceNote}</p>
        )}

        {!isUser && message.citations && message.citations.length > 0 && (
          <div className="mt-2 flex flex-wrap gap-1.5">
            {message.citations.map((c, i) => (
              <button
                key={c.chunk_id ?? c.task_id ?? c.project_id ?? i}
                onClick={() => onOpenCitation(c)}
                className="rounded-full border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-2 py-0.5 text-[11px] font-medium text-[var(--accent-indigo)] hover:bg-indigo-50"
                title={c.title}
              >
                [{i + 1}] {c.title}
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function CitationModal({ citation, onClose }: { citation: Citation; onClose: () => void }) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onClick={onClose}>
      <div
        onClick={(e) => e.stopPropagation()}
        className="max-h-[80vh] w-full max-w-lg overflow-y-auto rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 shadow-card"
      >
        <div className="flex items-start justify-between">
          <div>
            <h3 className="text-base font-semibold">{citation.title}</h3>
            <p className="text-xs text-[var(--text-muted)]">
              {citation.kind === "document"
                ? `Version ${citation.version_number} · similarity ${Math.round((citation.similarity ?? 0) * 100)}%`
                : "Project record"}
            </p>
          </div>
          <button onClick={onClose} className="text-sm text-[var(--text-muted)] hover:text-[var(--text-primary)]">
            Close
          </button>
        </div>
        <div className="mt-4 rounded-xl bg-[var(--bg-sunken)] p-3 text-sm whitespace-pre-wrap text-[var(--text-primary)]">
          {citation.excerpt}
        </div>
      </div>
    </div>
  );
}
