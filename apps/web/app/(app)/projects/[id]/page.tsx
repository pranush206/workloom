"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { apiClient, ApiError, Citation, ProjectDetailItem, TaskStatus } from "@/lib/api-client";
import { streamAsk } from "@/lib/ask-stream";
import { useAuth } from "@/lib/auth-context";

interface PersonLite {
  id: string;
  full_name: string;
}

const STATUS_LABELS: Record<TaskStatus, string> = {
  todo: "To do",
  in_progress: "In progress",
  blocked: "Blocked",
  done: "Done",
};

export default function ProjectDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const { user } = useAuth();
  const [project, setProject] = useState<ProjectDetailItem | null>(null);
  const [people, setPeople] = useState<PersonLite[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [proj, peopleList] = await Promise.all([
        apiClient.get<ProjectDetailItem>(`/api/projects/${params.id}`),
        apiClient.get<PersonLite[]>("/api/people"),
      ]);
      setProject(proj);
      setPeople(peopleList);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load project.");
    }
  }, [params.id]);

  useEffect(() => {
    load();
  }, [load]);

  if (error) return <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>;
  if (!project) return <p className="text-sm text-[var(--text-muted)]">Loading…</p>;

  const canManage = user?.roles.includes("admin") || project.owner_id === user?.id;
  const confirmedTasks = project.tasks.filter((t) => !t.proposed);
  const proposedTasks = project.tasks.filter((t) => t.proposed);

  return (
    <div className="space-y-6">
      <button onClick={() => router.push("/projects")} className="text-xs text-[var(--text-muted)] hover:underline">
        ← All projects
      </button>

      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{project.name}</h1>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">{project.description || "No description."}</p>
        <p className="mt-1 text-xs text-[var(--text-muted)]">
          Owner: {project.owner_name} · {project.done_count}/{project.task_count} tasks done
          {project.blocked_count > 0 && <> · {project.blocked_count} blocked</>}
          {project.overdue_count > 0 && <> · {project.overdue_count} overdue</>}
        </p>
      </div>

      <SummaryPanel projectName={project.name} />

      {proposedTasks.length > 0 && canManage && (
        <section className="rounded-2xl border border-dashed border-[var(--accent-indigo)] bg-indigo-50/40 p-6">
          <h2 className="text-sm font-semibold text-[var(--accent-indigo)]">Proposed by Project Agent — needs your review</h2>
          <ul className="mt-2 space-y-2">
            {proposedTasks.map((t) => (
              <li key={t.id} className="flex items-center justify-between rounded-lg bg-[var(--bg-surface)] px-3 py-2 text-sm">
                <span>{t.title}</span>
                <div className="flex gap-2">
                  <button
                    onClick={async () => {
                      await apiClient.post(`/api/projects/tasks/${t.id}/confirm`);
                      load();
                    }}
                    className="text-xs font-medium text-[var(--accent-teal)] hover:underline"
                  >
                    Confirm
                  </button>
                  <button
                    onClick={async () => {
                      await apiClient.delete(`/api/projects/tasks/${t.id}`);
                      load();
                    }}
                    className="text-xs font-medium text-red-600 hover:underline"
                  >
                    Dismiss
                  </button>
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 shadow-subtle">
        <h2 className="text-base font-semibold">Tasks</h2>
        {confirmedTasks.length === 0 ? (
          <p className="mt-3 text-sm text-[var(--text-muted)]">No tasks yet.</p>
        ) : (
          <ul className="mt-3 space-y-2">
            {confirmedTasks.map((t) => (
              <TaskRow key={t.id} task={t} canManage={canManage} people={people} onChanged={load} />
            ))}
          </ul>
        )}
        {canManage && <NewTaskForm projectId={project.id} people={people} onCreated={load} />}
        {canManage && <GitHubImportForm projectId={project.id} onImported={load} />}
      </section>
    </div>
  );
}

function GitHubImportForm({ projectId, onImported }: { projectId: string; onImported: () => void }) {
  const [repo, setRepo] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [result, setResult] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setIsSubmitting(true);
    setError(null);
    setResult(null);
    try {
      const res = await apiClient.post<{ fetched: number; imported: number; skipped_existing: number }>(
        `/api/projects/${projectId}/import/github`,
        { repo }
      );
      setResult(`Fetched ${res.fetched} open issue(s): imported ${res.imported} new, skipped ${res.skipped_existing} already imported.`);
      onImported();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Import failed.");
    } finally {
      setIsSubmitting(false);
    }
  }

  if (!expanded) {
    return (
      <button onClick={() => setExpanded(true)} className="mt-3 text-xs font-medium text-[var(--accent-indigo)] hover:underline">
        + Import issues from GitHub
      </button>
    );
  }

  return (
    <form onSubmit={handleSubmit} className="mt-4 border-t border-[var(--border-subtle)] pt-4">
      <p className="text-xs text-[var(--text-muted)]">Imports a public GitHub repo's open issues as tasks. Re-running only adds new ones.</p>
      <div className="mt-2 flex gap-2">
        <input
          value={repo}
          onChange={(e) => setRepo(e.target.value)}
          required
          placeholder="owner/repo"
          className="flex-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-1.5 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
        />
        <button
          disabled={isSubmitting}
          className="rounded-lg bg-[var(--accent-indigo)] px-3 py-1.5 text-xs font-medium text-white hover:bg-[var(--accent-indigo-hover)] disabled:opacity-60"
        >
          {isSubmitting ? "Importing…" : "Import"}
        </button>
      </div>
      {result && <p className="mt-2 text-xs text-[var(--accent-teal)]">{result}</p>}
      {error && <p className="mt-2 text-xs text-red-600">{error}</p>}
    </form>
  );
}

function SummaryPanel({ projectName }: { projectName: string }) {
  const [answer, setAnswer] = useState("");
  const [citations, setCitations] = useState<Citation[]>([]);
  const [isStreaming, setIsStreaming] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function getSummary() {
    setAnswer("");
    setCitations([]);
    setError(null);
    setIsStreaming(true);
    await streamAsk(`What is the status of ${projectName}? Mention any blockers or overdue tasks.`, null, {
      onDelta: (text) => setAnswer((prev) => prev + text),
      onDone: (_note, cites) => {
        setCitations(cites);
        setIsStreaming(false);
      },
      onError: (message) => {
        setError(message);
        setIsStreaming(false);
      },
    });
  }

  return (
    <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 shadow-subtle">
      <div className="flex items-center justify-between">
        <h2 className="text-base font-semibold">AI status summary</h2>
        <button
          onClick={getSummary}
          disabled={isStreaming}
          className="rounded-lg bg-[var(--accent-indigo)] px-3 py-1.5 text-xs font-medium text-white hover:bg-[var(--accent-indigo-hover)] disabled:opacity-60"
        >
          {isStreaming ? "Summarizing…" : "Summarize with Project Agent"}
        </button>
      </div>
      {error && <p className="mt-2 text-xs text-red-600">{error}</p>}
      {answer && (
        <div className="mt-3 rounded-xl bg-[var(--bg-sunken)] p-3 text-sm whitespace-pre-wrap text-[var(--text-primary)]">
          {answer}
          {citations.length > 0 && (
            <p className="mt-2 text-xs text-[var(--text-muted)]">Grounded in {citations.length} task/project record(s) above — every claim traces to a real row, not an estimate.</p>
          )}
        </div>
      )}
    </section>
  );
}

function TaskRow({
  task,
  canManage,
  people,
  onChanged,
}: {
  task: ProjectDetailItem["tasks"][number];
  canManage: boolean;
  people: PersonLite[];
  onChanged: () => void;
}) {
  const [busy, setBusy] = useState(false);

  async function setStatus(status: TaskStatus) {
    setBusy(true);
    try {
      const blocker_note = status === "blocked" ? prompt("What's blocking this task?") || "" : undefined;
      await apiClient.patch(`/api/projects/tasks/${task.id}`, { status, ...(blocker_note !== undefined ? { blocker_note } : {}) });
      onChanged();
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="rounded-xl border border-[var(--border-subtle)] p-3">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className={`text-sm font-medium ${task.status === "done" ? "text-[var(--text-muted)] line-through" : ""}`}>{task.title}</p>
          <p className="text-xs text-[var(--text-muted)]">
            {task.assignee_name ?? "Unassigned"}
            {task.due_date && <> · due {task.due_date}</>}
            {task.is_overdue && <span className="text-amber-700"> · overdue</span>}
          </p>
          {task.blocker_note && <p className="mt-1 text-xs text-red-600">Blocked: {task.blocker_note}</p>}
          {task.external_url && (
            <a href={task.external_url} target="_blank" rel="noreferrer" className="mt-1 inline-block text-xs text-[var(--accent-indigo)] hover:underline">
              View on GitHub →
            </a>
          )}
        </div>
        <select
          value={task.status}
          disabled={busy}
          onChange={(e) => setStatus(e.target.value as TaskStatus)}
          className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-2 py-1 text-xs outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
        >
          {(Object.keys(STATUS_LABELS) as TaskStatus[]).map((s) => (
            <option key={s} value={s}>
              {STATUS_LABELS[s]}
            </option>
          ))}
        </select>
      </div>
    </li>
  );
}

function NewTaskForm({ projectId, people, onCreated }: { projectId: string; people: PersonLite[]; onCreated: () => void }) {
  const [title, setTitle] = useState("");
  const [assigneeId, setAssigneeId] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setIsSubmitting(true);
    setError(null);
    try {
      await apiClient.post(`/api/projects/${projectId}/tasks`, {
        title,
        assignee_id: assigneeId || null,
        due_date: dueDate || null,
      });
      setTitle("");
      setAssigneeId("");
      setDueDate("");
      onCreated();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not add task.");
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="mt-4 flex flex-wrap gap-2 border-t border-[var(--border-subtle)] pt-4">
      <input
        value={title}
        onChange={(e) => setTitle(e.target.value)}
        required
        placeholder="New task title"
        className="min-w-[200px] flex-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
      />
      <select
        value={assigneeId}
        onChange={(e) => setAssigneeId(e.target.value)}
        className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-2 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
      >
        <option value="">Unassigned</option>
        {people.map((p) => (
          <option key={p.id} value={p.id}>
            {p.full_name}
          </option>
        ))}
      </select>
      <input
        type="date"
        value={dueDate}
        onChange={(e) => setDueDate(e.target.value)}
        className="rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-2 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
      />
      <button
        disabled={isSubmitting}
        className="rounded-lg bg-[var(--accent-indigo)] px-3 py-2 text-xs font-medium text-white hover:bg-[var(--accent-indigo-hover)] disabled:opacity-60"
      >
        Add task
      </button>
      {error && <p className="w-full text-xs text-red-600">{error}</p>}
    </form>
  );
}
