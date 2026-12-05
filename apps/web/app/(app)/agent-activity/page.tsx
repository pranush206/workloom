"use client";

import { useCallback, useEffect, useState } from "react";
import { apiClient, ApiError, AgentRunItem, AgentRunStatus, ReviewIssueItem } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";

const STATUS_STYLES: Record<AgentRunStatus, string> = {
  pending: "bg-[var(--bg-sunken)] text-[var(--text-secondary)]",
  running: "bg-indigo-100 text-[var(--accent-indigo)]",
  awaiting_approval: "bg-amber-50 text-amber-700",
  succeeded: "bg-teal-50 text-[var(--accent-teal)]",
  failed: "bg-red-50 text-red-700",
  cancelled: "bg-[var(--bg-sunken)] text-[var(--text-muted)]",
};

const AGENT_LABELS: Record<string, string> = {
  knowledge: "Knowledge Agent",
  project: "Project Agent",
  document_quality: "Document Quality Agent",
};

export default function AgentActivityPage() {
  const { user } = useAuth();
  const [runs, setRuns] = useState<AgentRunItem[]>([]);
  const [issues, setIssues] = useState<ReviewIssueItem[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [scanning, setScanning] = useState(false);
  const [expanded, setExpanded] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [runData, issueData] = await Promise.all([
        apiClient.get<AgentRunItem[]>("/api/agent-runs"),
        apiClient.get<ReviewIssueItem[]>("/api/review-issues"),
      ]);
      setRuns(runData);
      setIssues(issueData);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load agent activity.");
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function runScan() {
    setScanning(true);
    setError(null);
    try {
      await apiClient.post("/api/review-issues/scan");
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Scan failed.");
    } finally {
      setScanning(false);
    }
  }

  async function resolveIssue(id: string, action: "resolve" | "dismiss") {
    await apiClient.post(`/api/review-issues/${id}/${action}`);
    load();
  }

  const canRunScan = user?.roles.includes("admin") || user?.roles.includes("knowledge_editor");

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Agent Activity</h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Every agent run, the tools it used, real token counts, and the outcome — nothing fabricated.
          </p>
        </div>
        {canRunScan && (
          <button
            onClick={runScan}
            disabled={scanning}
            className="rounded-xl bg-[var(--accent-indigo)] px-4 py-2 text-sm font-medium text-white hover:bg-[var(--accent-indigo-hover)] disabled:opacity-60"
          >
            {scanning ? "Scanning…" : "Run document quality scan"}
          </button>
        )}
      </div>

      {error && <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>}

      {issues.filter((i) => i.status === "open").length > 0 && (
        <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 shadow-subtle">
          <h2 className="text-base font-semibold">Open review issues</h2>
          <ul className="mt-3 space-y-2">
            {issues
              .filter((i) => i.status === "open")
              .map((i) => (
                <li key={i.id} className="rounded-xl border border-amber-200 bg-amber-50/50 p-3 text-sm">
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <p className="font-medium">{i.title}</p>
                      <p className="mt-0.5 text-xs text-[var(--text-secondary)]">{i.detail}</p>
                      {i.routed_to_name && <p className="mt-1 text-xs text-[var(--text-muted)]">Routed to: {i.routed_to_name}</p>}
                    </div>
                    <div className="flex shrink-0 gap-2">
                      <button onClick={() => resolveIssue(i.id, "resolve")} className="text-xs font-medium text-[var(--accent-teal)] hover:underline">
                        Resolve
                      </button>
                      <button onClick={() => resolveIssue(i.id, "dismiss")} className="text-xs font-medium text-[var(--text-muted)] hover:underline">
                        Dismiss
                      </button>
                    </div>
                  </div>
                </li>
              ))}
          </ul>
        </section>
      )}

      <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 shadow-subtle">
        <h2 className="text-base font-semibold">Runs</h2>
        {runs.length === 0 ? (
          <p className="mt-3 text-sm text-[var(--text-muted)]">No agent runs yet — ask a question in Ask WorkLoom to see one here.</p>
        ) : (
          <ul className="mt-3 space-y-2">
            {runs.map((run) => (
              <li key={run.id} className="rounded-xl border border-[var(--border-subtle)] p-3">
                <button className="flex w-full items-start justify-between gap-3 text-left" onClick={() => setExpanded(expanded === run.id ? null : run.id)}>
                  <div>
                    <p className="text-sm font-medium">{run.task_summary}</p>
                    <p className="text-xs text-[var(--text-muted)]">
                      {AGENT_LABELS[run.agent] ?? run.agent} · {run.user_name} · {new Date(run.started_at).toLocaleString()}
                      {run.duration_ms != null && <> · {(run.duration_ms / 1000).toFixed(1)}s</>}
                    </p>
                  </div>
                  <span className={`shrink-0 rounded-full px-2 py-0.5 text-xs font-medium ${STATUS_STYLES[run.status]}`}>{run.status}</span>
                </button>

                {expanded === run.id && (
                  <div className="mt-3 space-y-2 border-t border-[var(--border-subtle)] pt-3 text-xs">
                    {run.result_summary && <p className="text-[var(--text-secondary)]">{run.result_summary}</p>}
                    {run.error_message && <p className="text-red-600">{run.error_message}</p>}
                    <div>
                      <p className="font-medium text-[var(--text-muted)]">Tool calls</p>
                      <ul className="mt-1 space-y-1">
                        {run.tool_calls.length === 0 && <li className="text-[var(--text-muted)]">None recorded.</li>}
                        {run.tool_calls.map((tc, i) => (
                          <li key={i} className="rounded bg-[var(--bg-sunken)] px-2 py-1">
                            <span className="font-medium">{tc.tool}</span> — {tc.detail}
                          </li>
                        ))}
                      </ul>
                    </div>
                    <p className="text-[var(--text-muted)]">
                      Model: {run.model_used ?? "—"} · Tokens:{" "}
                      {run.prompt_tokens != null ? `${run.prompt_tokens} prompt / ${run.completion_tokens} completion` : "not reported by provider"}
                      {" · Cost: not available for local models"}
                    </p>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
