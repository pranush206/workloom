"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { apiClient, ApiError, ProjectItem, ProjectStatus } from "@/lib/api-client";

const STATUS_STYLES: Record<ProjectStatus, string> = {
  active: "bg-teal-50 text-[var(--accent-teal)]",
  on_hold: "bg-amber-50 text-amber-700",
  completed: "bg-[var(--bg-sunken)] text-[var(--text-muted)]",
};

export default function ProjectsPage() {
  const [projects, setProjects] = useState<ProjectItem[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setProjects(await apiClient.get<ProjectItem[]>("/api/projects"));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load projects.");
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Projects</h1>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">
          Real projects, real tasks, and status summaries grounded in actual records.
        </p>
      </div>

      {error && <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>}

      <NewProjectForm onCreated={load} />

      {projects.length === 0 ? (
        <p className="text-sm text-[var(--text-muted)]">No projects yet — create one above.</p>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {projects.map((p) => (
            <Link
              key={p.id}
              href={`/projects/${p.id}`}
              className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5 shadow-subtle transition hover:border-[var(--accent-indigo)]"
            >
              <div className="flex items-start justify-between gap-2">
                <h2 className="text-sm font-semibold">{p.name}</h2>
                <span className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] font-medium ${STATUS_STYLES[p.status]}`}>
                  {p.status.replace("_", " ")}
                </span>
              </div>
              <p className="mt-1 line-clamp-2 text-xs text-[var(--text-secondary)]">{p.description || "No description."}</p>
              <p className="mt-2 text-xs text-[var(--text-muted)]">Owner: {p.owner_name}</p>
              <div className="mt-3 flex gap-3 text-xs">
                <span className="text-[var(--text-secondary)]">{p.done_count}/{p.task_count} done</span>
                {p.blocked_count > 0 && <span className="text-red-600">{p.blocked_count} blocked</span>}
                {p.overdue_count > 0 && <span className="text-amber-700">{p.overdue_count} overdue</span>}
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}

function NewProjectForm({ onCreated }: { onCreated: () => void }) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setIsSubmitting(true);
    setError(null);
    try {
      await apiClient.post("/api/projects", { name, description });
      setName("");
      setDescription("");
      setExpanded(false);
      onCreated();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create project.");
    } finally {
      setIsSubmitting(false);
    }
  }

  if (!expanded) {
    return (
      <button
        onClick={() => setExpanded(true)}
        className="rounded-xl bg-[var(--accent-indigo)] px-4 py-2 text-sm font-medium text-white hover:bg-[var(--accent-indigo-hover)]"
      >
        + New project
      </button>
    );
  }

  return (
    <form onSubmit={handleSubmit} className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 shadow-subtle">
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          required
          placeholder="Project name"
          className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)] sm:col-span-2"
        />
        <textarea
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          placeholder="Description (optional)"
          rows={2}
          className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)] sm:col-span-2"
        />
      </div>
      {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
      <div className="mt-3 flex gap-2">
        <button
          disabled={isSubmitting}
          className="rounded-xl bg-[var(--accent-indigo)] px-4 py-2 text-sm font-medium text-white hover:bg-[var(--accent-indigo-hover)] disabled:opacity-60"
        >
          {isSubmitting ? "Creating…" : "Create project"}
        </button>
        <button type="button" onClick={() => setExpanded(false)} className="text-sm text-[var(--text-muted)] hover:underline">
          Cancel
        </button>
      </div>
    </form>
  );
}
