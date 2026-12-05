"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { apiClient, ApiError, WorkRequest } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";

const STATUS_STYLES: Record<string, string> = {
  pending_approval: "bg-[var(--bg-sunken)] text-[var(--text-secondary)]",
  approved: "bg-indigo-100 text-[var(--accent-indigo)]",
  fulfilled: "bg-teal-50 text-[var(--accent-teal)]",
  rejected: "bg-red-50 text-red-700",
  cancelled: "bg-[var(--bg-sunken)] text-[var(--text-muted)]",
};

const STATUS_LABELS: Record<string, string> = {
  pending_approval: "Pending approval",
  approved: "Approved — awaiting fulfillment",
  fulfilled: "Fulfilled",
  rejected: "Rejected",
  cancelled: "Cancelled",
};

export default function RequestsPage() {
  const { user } = useAuth();
  const [requests, setRequests] = useState<WorkRequest[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const data = await apiClient.get<WorkRequest[]>("/api/requests");
      setRequests(data);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load requests.");
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const mine = requests.filter((r) => r.requester_id === user?.id);
  const needsDecision = requests.filter((r) => r.can_decide && r.status === "pending_approval");
  const needsFulfillment = requests.filter((r) => r.can_fulfill);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Requests & Approvals</h1>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">
          Equipment and access requests, routed to the right approver automatically.
        </p>
      </div>

      {error && <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>}

      <NewRequestForm onCreated={load} />

      {needsDecision.length > 0 && (
        <RequestSection title="Needs your approval" requests={needsDecision} currentUserId={user?.id} onChanged={load} />
      )}
      {needsFulfillment.length > 0 && needsFulfillment.some((r) => !needsDecision.includes(r)) && (
        <RequestSection
          title="Ready to fulfill"
          requests={needsFulfillment.filter((r) => r.status === "approved")}
          currentUserId={user?.id}
          onChanged={load}
        />
      )}
      <RequestSection title="My requests" requests={mine} currentUserId={user?.id} onChanged={load} />
    </div>
  );
}

function NewRequestForm({ onCreated }: { onCreated: () => void }) {
  const [requestType, setRequestType] = useState<"equipment" | "access">("equipment");
  const [title, setTitle] = useState("");
  const [details, setDetails] = useState("");
  const [idempotencyKey, setIdempotencyKey] = useState(() => crypto.randomUUID());
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setIsSubmitting(true);
    setError(null);
    try {
      await apiClient.post("/api/requests", { request_type: requestType, title, details, idempotency_key: idempotencyKey });
      setTitle("");
      setDetails("");
      setIdempotencyKey(crypto.randomUUID());
      onCreated();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not submit request.");
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 shadow-subtle">
      <h2 className="text-base font-semibold">New request</h2>
      <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
        <select
          value={requestType}
          onChange={(e) => setRequestType(e.target.value as "equipment" | "access")}
          className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
        >
          <option value="equipment">Equipment</option>
          <option value="access">System access</option>
        </select>
        <input
          placeholder={requestType === "equipment" ? "e.g. 27-inch monitor" : "e.g. Salesforce admin access"}
          required
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)] sm:col-span-2"
        />
        <textarea
          placeholder="Details / justification (optional)"
          value={details}
          onChange={(e) => setDetails(e.target.value)}
          rows={2}
          className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)] sm:col-span-3"
        />
      </div>
      {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
      <button
        disabled={isSubmitting}
        className="mt-3 rounded-xl bg-[var(--accent-indigo)] px-4 py-2 text-sm font-medium text-white hover:bg-[var(--accent-indigo-hover)] disabled:opacity-60"
      >
        {isSubmitting ? "Submitting…" : "Submit request"}
      </button>
    </form>
  );
}

function RequestSection({
  title,
  requests,
  currentUserId,
  onChanged,
}: {
  title: string;
  requests: WorkRequest[];
  currentUserId?: string;
  onChanged: () => void;
}) {
  return (
    <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 shadow-subtle">
      <h2 className="text-base font-semibold">{title}</h2>
      {requests.length === 0 ? (
        <p className="mt-3 text-sm text-[var(--text-muted)]">Nothing here.</p>
      ) : (
        <ul className="mt-3 space-y-3">
          {requests.map((r) => (
            <RequestRow key={r.id} request={r} currentUserId={currentUserId} onChanged={onChanged} />
          ))}
        </ul>
      )}
    </section>
  );
}

function RequestRow({ request, currentUserId, onChanged }: { request: WorkRequest; currentUserId?: string; onChanged: () => void }) {
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function act(action: "approve" | "reject" | "fulfill" | "cancel") {
    setBusy(true);
    setError(null);
    try {
      await apiClient.post(`/api/requests/${request.id}/${action}`, action === "cancel" ? undefined : { note: note || null });
      setNote("");
      onChanged();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Action failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="rounded-xl border border-[var(--border-subtle)] p-4">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-sm font-medium">{request.title}</p>
          <p className="text-xs text-[var(--text-muted)]">
            {request.request_type} · requested by {request.requester_name}
          </p>
          {request.details && <p className="mt-1 text-xs text-[var(--text-secondary)]">{request.details}</p>}
          {request.decision_note && <p className="mt-1 text-xs italic text-[var(--text-muted)]">"{request.decision_note}"</p>}
        </div>
        <span className={`shrink-0 rounded-full px-2 py-0.5 text-xs font-medium ${STATUS_STYLES[request.status]}`}>
          {STATUS_LABELS[request.status] ?? request.status}
        </span>
      </div>

      {(request.can_decide && request.status === "pending_approval") || (request.can_fulfill && request.status === "approved") ? (
        <div className="mt-3 space-y-2 border-t border-[var(--border-subtle)] pt-3">
          <input
            placeholder="Optional note"
            value={note}
            onChange={(e) => setNote(e.target.value)}
            className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-2.5 py-1.5 text-xs outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
          />
          <div className="flex gap-2">
            {request.can_decide && request.status === "pending_approval" && (
              <>
                <button disabled={busy} onClick={() => act("approve")} className="rounded-lg bg-[var(--accent-teal)] px-3 py-1.5 text-xs font-medium text-white disabled:opacity-60">
                  Approve
                </button>
                <button disabled={busy} onClick={() => act("reject")} className="rounded-lg border border-red-200 px-3 py-1.5 text-xs font-medium text-red-700 disabled:opacity-60">
                  Reject
                </button>
              </>
            )}
            {request.can_fulfill && request.status === "approved" && (
              <button disabled={busy} onClick={() => act("fulfill")} className="rounded-lg bg-[var(--accent-indigo)] px-3 py-1.5 text-xs font-medium text-white disabled:opacity-60">
                Mark fulfilled
              </button>
            )}
          </div>
        </div>
      ) : null}

      {request.requester_id === currentUserId && request.status === "pending_approval" && (
        <button disabled={busy} onClick={() => act("cancel")} className="mt-2 text-xs font-medium text-[var(--text-muted)] hover:underline">
          Cancel request
        </button>
      )}

      {error && <p className="mt-2 text-xs text-red-600">{error}</p>}
    </li>
  );
}
