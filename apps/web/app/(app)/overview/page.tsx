"use client";

import { useEffect, useState } from "react";
import { apiClient, ApiError } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";

interface OrgStats {
  organization_name: string;
  user_count: number;
  active_user_count: number;
  department_count: number;
}

export default function OverviewPage() {
  const { user } = useAuth();
  const [stats, setStats] = useState<OrgStats | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiClient
      .get<OrgStats>("/api/org/stats")
      .then(setStats)
      .catch((err) => setError(err instanceof ApiError ? err.message : "Could not load organization stats."));
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Welcome, {user?.full_name?.split(" ")[0]}</h1>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">
          {stats ? stats.organization_name : "WorkLoom"} workspace overview.
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <StatCard label="People" value={stats ? `${stats.active_user_count} active` : undefined} sub={stats ? `${stats.user_count} total` : undefined} />
        <StatCard label="Departments" value={stats ? String(stats.department_count) : undefined} />
        <StatCard label="Your roles" value={user?.roles.join(", ") || "employee"} />
      </div>

      <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 shadow-subtle">
        <h2 className="text-base font-semibold">Getting started</h2>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">
          Knowledge ingestion, Ask WorkLoom, requests &amp; approvals, IT support, and onboarding are
          live. Projects, People, and Agent Activity are still ahead — see the README for what's
          verified at each stage.
        </p>
        <ul className="mt-4 space-y-2 text-sm">
          <ChecklistItem done label="Sign in with your administrator account" />
          <ChecklistItem done={!!stats && stats.department_count > 0} label="Create your first department (Administration)" />
          <ChecklistItem done={!!stats && stats.user_count > 1} label="Invite a teammate (Administration)" />
          <ChecklistItem done={!!stats && stats.department_count > 0} label="Mark a department manager so requests route correctly (Administration)" />
          <ChecklistItem done={false} label="Upload a document (Knowledge) and ask about it (Ask WorkLoom)" />
        </ul>
      </div>
    </div>
  );
}

function StatCard({ label, value, sub }: { label: string; value?: string; sub?: string }) {
  return (
    <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5 shadow-subtle">
      <p className="text-sm text-[var(--text-muted)]">{label}</p>
      <p className="mt-2 text-2xl font-semibold tracking-tight">{value ?? "—"}</p>
      {sub && <p className="mt-0.5 text-xs text-[var(--text-muted)]">{sub}</p>}
    </div>
  );
}

function ChecklistItem({ done, label }: { done: boolean; label: string }) {
  return (
    <li className="flex items-center gap-2">
      <span
        className={`flex h-4 w-4 items-center justify-center rounded-full text-[10px] ${
          done ? "bg-[var(--accent-teal)] text-white" : "border border-[var(--border-subtle)]"
        }`}
      >
        {done ? "✓" : ""}
      </span>
      <span className={done ? "text-[var(--text-secondary)] line-through" : "text-[var(--text-primary)]"}>
        {label}
      </span>
    </li>
  );
}
