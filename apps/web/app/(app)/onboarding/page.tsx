"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  apiClient,
  ApiError,
  OnboardingAssignmentItem,
  OnboardingTemplateItem,
} from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";

interface AdminUser {
  id: string;
  full_name: string;
  email: string;
}

export default function OnboardingPage() {
  const { user } = useAuth();
  const [templates, setTemplates] = useState<OnboardingTemplateItem[]>([]);
  const [assignments, setAssignments] = useState<OnboardingAssignmentItem[]>([]);
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const calls: Promise<unknown>[] = [
        apiClient.get<OnboardingTemplateItem[]>("/api/onboarding/templates"),
        apiClient.get<OnboardingAssignmentItem[]>("/api/onboarding/assignments"),
      ];
      if (user?.roles.includes("admin")) calls.push(apiClient.get<AdminUser[]>("/api/users"));
      const results = await Promise.all(calls);
      setTemplates(results[0] as OnboardingTemplateItem[]);
      setAssignments(results[1] as OnboardingAssignmentItem[]);
      if (results[2]) setUsers(results[2] as AdminUser[]);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load onboarding data.");
    }
  }, [user?.roles]);

  useEffect(() => {
    load();
  }, [load]);

  const myAssignments = assignments.filter((a) => a.employee_id === user?.id);
  const otherAssignments = assignments.filter((a) => a.employee_id !== user?.id);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Onboarding</h1>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">
          Real checklists, assigned from real templates, with progress calculated from completed tasks.
        </p>
      </div>

      {error && <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>}

      {myAssignments.length > 0 && (
        <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 shadow-subtle">
          <h2 className="text-base font-semibold">My checklist</h2>
          <div className="mt-3 space-y-4">
            {myAssignments.map((a) => (
              <AssignmentCard key={a.id} assignment={a} canToggle onChanged={load} />
            ))}
          </div>
        </section>
      )}

      {otherAssignments.length > 0 && (
        <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 shadow-subtle">
          <h2 className="text-base font-semibold">{user?.roles.includes("admin") ? "All assignments" : "Your team"}</h2>
          <div className="mt-3 space-y-4">
            {otherAssignments.map((a) => (
              <AssignmentCard key={a.id} assignment={a} canToggle={false} onChanged={load} />
            ))}
          </div>
        </section>
      )}

      {user?.roles.includes("admin") && <AdminPanel templates={templates} users={users} onChanged={load} />}
    </div>
  );
}

function AssignmentCard({
  assignment,
  canToggle,
  onChanged,
}: {
  assignment: OnboardingAssignmentItem;
  canToggle: boolean;
  onChanged: () => void;
}) {
  const [busyTask, setBusyTask] = useState<string | null>(null);

  async function toggle(taskId: string, isComplete: boolean) {
    setBusyTask(taskId);
    try {
      await apiClient.patch(`/api/onboarding/tasks/${taskId}`, { is_complete: isComplete });
      onChanged();
    } finally {
      setBusyTask(null);
    }
  }

  return (
    <div className="rounded-xl border border-[var(--border-subtle)] p-4">
      <div className="flex items-center justify-between">
        <div>
          <p className="text-sm font-medium">{assignment.template_name}</p>
          {!canToggle && <p className="text-xs text-[var(--text-muted)]">{assignment.employee_name}</p>}
        </div>
        <span className="text-xs font-medium text-[var(--text-secondary)]">{assignment.progress_percent}%</span>
      </div>
      <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-[var(--bg-sunken)]">
        <div className="h-full bg-[var(--accent-teal)] transition-all" style={{ width: `${assignment.progress_percent}%` }} />
      </div>
      <ul className="mt-3 space-y-1.5">
        {assignment.tasks.map((t) => (
          <li key={t.id} className="flex items-start gap-2 text-sm">
            <input
              type="checkbox"
              checked={t.is_complete}
              disabled={!canToggle || busyTask === t.id}
              onChange={(e) => toggle(t.id, e.target.checked)}
              className="mt-0.5"
            />
            <span className={t.is_complete ? "text-[var(--text-muted)] line-through" : "text-[var(--text-primary)]"}>{t.title}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function AdminPanel({
  templates,
  users,
  onChanged,
}: {
  templates: OnboardingTemplateItem[];
  users: AdminUser[];
  onChanged: () => void;
}) {
  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
      <TemplateForm onCreated={onChanged} />
      <AssignForm templates={templates} users={users} onAssigned={onChanged} />
    </div>
  );
}

function TemplateForm({ onCreated }: { onCreated: () => void }) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [tasks, setTasks] = useState<string[]>([""]);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setIsSubmitting(true);
    setError(null);
    try {
      await apiClient.post("/api/onboarding/templates", {
        name,
        description,
        tasks: tasks.filter((t) => t.trim()).map((title) => ({ title, description: "" })),
      });
      setName("");
      setDescription("");
      setTasks([""]);
      onCreated();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create template.");
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 shadow-subtle">
      <h2 className="text-base font-semibold">New onboarding template</h2>
      <div className="mt-3 space-y-2">
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          required
          placeholder="Template name"
          className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
        />
        <input
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder="Description (optional)"
          className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
        />
        {tasks.map((task, i) => (
          <input
            key={i}
            value={task}
            onChange={(e) => setTasks((prev) => prev.map((t, idx) => (idx === i ? e.target.value : t)))}
            placeholder={`Task ${i + 1}`}
            className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
          />
        ))}
        <button type="button" onClick={() => setTasks((prev) => [...prev, ""])} className="text-xs font-medium text-[var(--accent-indigo)] hover:underline">
          + Add task
        </button>
      </div>
      {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
      <button
        disabled={isSubmitting}
        className="mt-3 rounded-xl bg-[var(--accent-indigo)] px-4 py-2 text-sm font-medium text-white hover:bg-[var(--accent-indigo-hover)] disabled:opacity-60"
      >
        {isSubmitting ? "Creating…" : "Create template"}
      </button>
    </form>
  );
}

function AssignForm({
  templates,
  users,
  onAssigned,
}: {
  templates: OnboardingTemplateItem[];
  users: AdminUser[];
  onAssigned: () => void;
}) {
  const [templateId, setTemplateId] = useState("");
  const [employeeId, setEmployeeId] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setIsSubmitting(true);
    setError(null);
    try {
      await apiClient.post("/api/onboarding/assignments", { template_id: templateId, employee_id: employeeId });
      onAssigned();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not assign template.");
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <form onSubmit={handleSubmit} className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 shadow-subtle">
      <h2 className="text-base font-semibold">Assign onboarding</h2>
      <div className="mt-3 space-y-2">
        <select
          value={templateId}
          onChange={(e) => setTemplateId(e.target.value)}
          required
          className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
        >
          <option value="">Choose a template…</option>
          {templates.map((t) => (
            <option key={t.id} value={t.id}>
              {t.name} ({t.tasks.length} tasks)
            </option>
          ))}
        </select>
        <select
          value={employeeId}
          onChange={(e) => setEmployeeId(e.target.value)}
          required
          className="w-full rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
        >
          <option value="">Choose an employee…</option>
          {users.map((u) => (
            <option key={u.id} value={u.id}>
              {u.full_name} ({u.email})
            </option>
          ))}
        </select>
      </div>
      {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
      <button
        disabled={isSubmitting || !templateId || !employeeId}
        className="mt-3 rounded-xl bg-[var(--accent-indigo)] px-4 py-2 text-sm font-medium text-white hover:bg-[var(--accent-indigo-hover)] disabled:opacity-60"
      >
        {isSubmitting ? "Assigning…" : "Assign"}
      </button>
    </form>
  );
}
