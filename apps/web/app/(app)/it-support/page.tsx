"use client";

import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { apiClient, ApiError, SupportTicket, TicketStatus } from "@/lib/api-client";
import { streamAsk } from "@/lib/ask-stream";
import { useAuth } from "@/lib/auth-context";

const STATUS_LABELS: Record<TicketStatus, string> = {
  open: "Open",
  awaiting_employee: "Awaiting you",
  in_progress: "In progress",
  resolved: "Resolved",
  closed: "Closed",
};

const STATUS_STYLES: Record<TicketStatus, string> = {
  open: "bg-[var(--bg-sunken)] text-[var(--text-secondary)]",
  awaiting_employee: "bg-amber-50 text-amber-700",
  in_progress: "bg-indigo-100 text-[var(--accent-indigo)]",
  resolved: "bg-teal-50 text-[var(--accent-teal)]",
  closed: "bg-[var(--bg-sunken)] text-[var(--text-muted)]",
};

export default function ItSupportPage() {
  const { user } = useAuth();
  const [tickets, setTickets] = useState<SupportTicket[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setTickets(await apiClient.get<SupportTicket[]>("/api/tickets"));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load tickets.");
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const mine = tickets.filter((t) => t.requester_id === user?.id);
  const assignedOrAll = user?.roles.includes("admin") ? tickets : tickets.filter((t) => t.assigned_to === user?.id);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">IT Support</h1>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">
          Describe your issue to get documented guidance first; create a ticket if it's still unresolved.
        </p>
      </div>

      {error && <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>}

      <GuidancePanel onTicketCreated={load} />

      <TicketSection title="My tickets" tickets={mine} isStaffView={false} onChanged={load} currentUserId={user?.id} />

      {(user?.roles.includes("admin") || assignedOrAll.length > 0) && (
        <TicketSection
          title={user?.roles.includes("admin") ? "All tickets" : "Assigned to me"}
          tickets={assignedOrAll}
          isStaffView={!!user?.roles.includes("admin")}
          onChanged={load}
          currentUserId={user?.id}
        />
      )}
    </div>
  );
}

function GuidancePanel({ onTicketCreated }: { onTicketCreated: () => void }) {
  const [question, setQuestion] = useState("");
  const [answer, setAnswer] = useState("");
  const [isStreaming, setIsStreaming] = useState(false);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [showTicketForm, setShowTicketForm] = useState(false);
  const [subject, setSubject] = useState("");
  const [attemptedSteps, setAttemptedSteps] = useState("");
  const [isSubmittingTicket, setIsSubmittingTicket] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const idempotencyKey = useRef(crypto.randomUUID());

  async function handleAsk(e: FormEvent) {
    e.preventDefault();
    if (!question.trim() || isStreaming) return;
    setAnswer("");
    setIsStreaming(true);
    setShowTicketForm(false);
    setSubject(question);

    await streamAsk(question, null, {
      onConversation: (id) => setConversationId(id),
      onDelta: (text) => setAnswer((prev) => prev + text),
      onDone: () => {
        setIsStreaming(false);
        setShowTicketForm(true);
      },
      onError: (message) => {
        setError(message);
        setIsStreaming(false);
      },
    });
  }

  async function handleCreateTicket(e: FormEvent) {
    e.preventDefault();
    setIsSubmittingTicket(true);
    setError(null);
    try {
      await apiClient.post("/api/tickets", {
        subject,
        description: question,
        attempted_steps: attemptedSteps || null,
        source_conversation_id: conversationId,
        idempotency_key: idempotencyKey.current,
      });
      setQuestion("");
      setAnswer("");
      setShowTicketForm(false);
      setAttemptedSteps("");
      idempotencyKey.current = crypto.randomUUID();
      onTicketCreated();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create ticket.");
    } finally {
      setIsSubmittingTicket(false);
    }
  }

  return (
    <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 shadow-subtle">
      <form onSubmit={handleAsk} className="flex gap-2">
        <input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Describe your issue…"
          disabled={isStreaming}
          className="flex-1 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)] disabled:opacity-60"
        />
        <button
          disabled={isStreaming || !question.trim()}
          className="rounded-xl bg-[var(--accent-indigo)] px-4 py-2 text-sm font-medium text-white hover:bg-[var(--accent-indigo-hover)] disabled:opacity-60"
        >
          {isStreaming ? "Looking…" : "Get guidance"}
        </button>
      </form>

      {error && <p className="mt-3 text-sm text-red-600">{error}</p>}

      {(answer || isStreaming) && (
        <div className="mt-4 rounded-xl bg-[var(--bg-sunken)] p-4 text-sm whitespace-pre-wrap text-[var(--text-primary)]">
          {answer || "Thinking…"}
        </div>
      )}

      {showTicketForm && (
        <form onSubmit={handleCreateTicket} className="mt-4 space-y-2 border-t border-[var(--border-subtle)] pt-4">
          <p className="text-xs text-[var(--text-muted)]">Still stuck? Create a ticket — it'll include this conversation as context.</p>
          <input
            value={subject}
            onChange={(e) => setSubject(e.target.value)}
            required
            placeholder="Subject"
            className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
          />
          <input
            value={attemptedSteps}
            onChange={(e) => setAttemptedSteps(e.target.value)}
            placeholder="What have you already tried? (optional)"
            className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
          />
          <button
            disabled={isSubmittingTicket}
            className="rounded-xl bg-[var(--accent-indigo)] px-4 py-2 text-xs font-medium text-white hover:bg-[var(--accent-indigo-hover)] disabled:opacity-60"
          >
            {isSubmittingTicket ? "Creating…" : "Create ticket"}
          </button>
        </form>
      )}
    </div>
  );
}

function TicketSection({
  title,
  tickets,
  isStaffView,
  onChanged,
  currentUserId,
}: {
  title: string;
  tickets: SupportTicket[];
  isStaffView: boolean;
  onChanged: () => void;
  currentUserId?: string;
}) {
  return (
    <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 shadow-subtle">
      <h2 className="text-base font-semibold">{title}</h2>
      {tickets.length === 0 ? (
        <p className="mt-3 text-sm text-[var(--text-muted)]">No tickets here.</p>
      ) : (
        <ul className="mt-3 space-y-3">
          {tickets.map((t) => (
            <TicketRow key={t.id} ticket={t} isStaffView={isStaffView} onChanged={onChanged} currentUserId={currentUserId} />
          ))}
        </ul>
      )}
    </section>
  );
}

function TicketRow({
  ticket,
  isStaffView,
  onChanged,
  currentUserId,
}: {
  ticket: SupportTicket;
  isStaffView: boolean;
  onChanged: () => void;
  currentUserId?: string;
}) {
  const [expanded, setExpanded] = useState(false);
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function addComment() {
    if (!comment.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await apiClient.post(`/api/tickets/${ticket.id}/comments`, { content: comment });
      setComment("");
      onChanged();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not add comment.");
    } finally {
      setBusy(false);
    }
  }

  async function updateStatus(status: TicketStatus) {
    setBusy(true);
    setError(null);
    try {
      await apiClient.patch(`/api/tickets/${ticket.id}`, { status });
      onChanged();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not update ticket.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="rounded-xl border border-[var(--border-subtle)] p-4">
      <button className="flex w-full items-start justify-between gap-3 text-left" onClick={() => setExpanded((v) => !v)}>
        <div>
          <p className="text-sm font-medium">{ticket.subject}</p>
          <p className="text-xs text-[var(--text-muted)]">by {ticket.requester_name}</p>
        </div>
        <span className={`shrink-0 rounded-full px-2 py-0.5 text-xs font-medium ${STATUS_STYLES[ticket.status]}`}>
          {STATUS_LABELS[ticket.status]}
        </span>
      </button>

      {expanded && (
        <div className="mt-3 space-y-3 border-t border-[var(--border-subtle)] pt-3">
          <p className="text-sm text-[var(--text-secondary)]">{ticket.description}</p>
          {ticket.attempted_steps && <p className="text-xs text-[var(--text-muted)]">Tried already: {ticket.attempted_steps}</p>}

          {ticket.comments.length > 0 && (
            <div className="space-y-2">
              {ticket.comments.map((c) => (
                <div key={c.id} className="rounded-lg bg-[var(--bg-sunken)] p-2.5 text-xs">
                  <p className="font-medium text-[var(--text-primary)]">{c.author_name}</p>
                  <p className="mt-0.5 text-[var(--text-secondary)]">{c.content}</p>
                </div>
              ))}
            </div>
          )}

          <div className="flex gap-2">
            <input
              value={comment}
              onChange={(e) => setComment(e.target.value)}
              placeholder="Add a comment…"
              className="flex-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-2.5 py-1.5 text-xs outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
            />
            <button disabled={busy} onClick={addComment} className="rounded-lg bg-[var(--accent-indigo)] px-3 py-1.5 text-xs font-medium text-white disabled:opacity-60">
              Send
            </button>
          </div>

          {isStaffView && (
            <div className="flex flex-wrap gap-2">
              {(["in_progress", "awaiting_employee", "resolved", "closed"] as TicketStatus[]).map((s) => (
                <button
                  key={s}
                  disabled={busy || ticket.status === s}
                  onClick={() => updateStatus(s)}
                  className="rounded-lg border border-[var(--border-subtle)] px-2.5 py-1 text-xs font-medium text-[var(--text-secondary)] hover:bg-[var(--bg-sunken)] disabled:opacity-40"
                >
                  Mark {STATUS_LABELS[s].toLowerCase()}
                </button>
              ))}
            </div>
          )}

          {error && <p className="text-xs text-red-600">{error}</p>}
        </div>
      )}
    </li>
  );
}
