"use client";

import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { apiClient, ApiError, WorkLoomDocument, Visibility } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";

interface Department {
  id: string;
  name: string;
}

const STATUS_STYLES: Record<string, string> = {
  uploaded: "bg-[var(--bg-sunken)] text-[var(--text-secondary)]",
  queued: "bg-[var(--bg-sunken)] text-[var(--text-secondary)]",
  processing: "bg-indigo-100 text-[var(--accent-indigo)]",
  indexed: "bg-teal-50 text-[var(--accent-teal)]",
  failed: "bg-red-50 text-red-700",
};

const STATUS_LABELS: Record<string, string> = {
  uploaded: "Uploaded",
  queued: "Queued",
  processing: "Processing",
  indexed: "Indexed",
  failed: "Failed",
};

const NON_TERMINAL = new Set(["uploaded", "queued", "processing"]);

export default function KnowledgePage() {
  const { user } = useAuth();
  const [documents, setDocuments] = useState<WorkLoomDocument[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [previewDoc, setPreviewDoc] = useState<WorkLoomDocument | null>(null);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  const load = useCallback(async (query?: string) => {
    try {
      const path = query ? `/api/documents?search=${encodeURIComponent(query)}` : "/api/documents";
      const [docs, depts] = await Promise.all([
        apiClient.get<WorkLoomDocument[]>(path),
        apiClient.get<Department[]>("/api/departments"),
      ]);
      setDocuments(docs);
      setDepartments(depts);
      setError(null);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load documents.");
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    const hasActive = documents.some((d) => d.current_version && NON_TERMINAL.has(d.current_version.status));
    if (hasActive && !pollRef.current) {
      pollRef.current = setInterval(() => load(search), 3000);
    } else if (!hasActive && pollRef.current) {
      clearInterval(pollRef.current);
      pollRef.current = null;
    }
    return () => {
      if (pollRef.current) {
        clearInterval(pollRef.current);
        pollRef.current = null;
      }
    };
  }, [documents, load, search]);

  async function handleRetry(doc: WorkLoomDocument) {
    try {
      await apiClient.post(`/api/documents/${doc.id}/retry`);
      load(search);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Retry failed.");
    }
  }

  async function handleCancel(doc: WorkLoomDocument) {
    try {
      await apiClient.post(`/api/documents/${doc.id}/cancel`);
      load(search);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Cancel failed.");
    }
  }

  async function handleDelete(doc: WorkLoomDocument) {
    if (!confirm(`Delete "${doc.title}"? This removes it from search immediately.`)) return;
    try {
      await apiClient.delete(`/api/documents/${doc.id}`);
      load(search);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Delete failed.");
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Knowledge</h1>
          <p className="mt-1 text-sm text-[var(--text-secondary)]">
            Upload company documents so Ask WorkLoom can answer questions with real citations.
          </p>
        </div>
      </div>

      {error && <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>}

      <UploadForm departments={departments} onUploaded={() => load(search)} />
      <ImportUrlForm onImported={() => load(search)} />

      <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 shadow-subtle">
        <div className="flex items-center justify-between gap-3">
          <h2 className="text-base font-semibold">Documents</h2>
          <input
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              load(e.target.value);
            }}
            placeholder="Search by title…"
            className="w-64 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-1.5 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
          />
        </div>

        {documents.length === 0 ? (
          <p className="mt-6 text-sm text-[var(--text-muted)]">
            No documents yet. Upload a PDF, DOCX, TXT, Markdown, or CSV file above to get started.
          </p>
        ) : (
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="text-[var(--text-muted)]">
                <tr>
                  <th className="py-2 pr-4">Title</th>
                  <th className="py-2 pr-4">Visibility</th>
                  <th className="py-2 pr-4">Status</th>
                  <th className="py-2 pr-4">Versions</th>
                  <th className="py-2 pr-4">Updated</th>
                  <th className="py-2"></th>
                </tr>
              </thead>
              <tbody>
                {documents.map((doc) => {
                  const status = doc.current_version?.status ?? "uploaded";
                  const dept = departments.find((d) => d.id === doc.department_id);
                  return (
                    <tr key={doc.id} className="border-t border-[var(--border-subtle)] align-top">
                      <td className="py-2 pr-4">
                        <button
                          onClick={() => setPreviewDoc(doc)}
                          disabled={status !== "indexed"}
                          className="text-left font-medium text-[var(--text-primary)] hover:text-[var(--accent-indigo)] disabled:cursor-default disabled:hover:text-[var(--text-primary)]"
                        >
                          {doc.title}
                        </button>
                        {doc.is_stale && (
                          <span className="ml-2 rounded-full bg-amber-50 px-2 py-0.5 text-[10px] font-medium text-amber-700">
                            Review due
                          </span>
                        )}
                        {doc.tags.length > 0 && (
                          <div className="mt-1 flex flex-wrap gap-1">
                            {doc.tags.map((t) => (
                              <span key={t} className="rounded-full bg-[var(--bg-sunken)] px-2 py-0.5 text-[10px] text-[var(--text-muted)]">
                                {t}
                              </span>
                            ))}
                          </div>
                        )}
                      </td>
                      <td className="py-2 pr-4 text-[var(--text-secondary)]">
                        {doc.visibility === "department" ? dept?.name || "Department" : doc.visibility}
                      </td>
                      <td className="py-2 pr-4">
                        <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${STATUS_STYLES[status]}`}>
                          {STATUS_LABELS[status]}
                        </span>
                        {doc.current_version?.error_message && (
                          <p className="mt-1 max-w-xs text-xs text-red-600">{doc.current_version.error_message}</p>
                        )}
                      </td>
                      <td className="py-2 pr-4 text-[var(--text-secondary)]">{doc.version_count}</td>
                      <td className="py-2 pr-4 text-[var(--text-secondary)]">
                        {new Date(doc.updated_at).toLocaleDateString()}
                      </td>
                      <td className="py-2 text-right whitespace-nowrap">
                        {status === "failed" && (
                          <button onClick={() => handleRetry(doc)} className="mr-3 text-xs font-medium text-[var(--accent-indigo)] hover:underline">
                            Retry
                          </button>
                        )}
                        {(status === "queued" || status === "processing") && (
                          <button onClick={() => handleCancel(doc)} className="mr-3 text-xs font-medium text-[var(--text-muted)] hover:underline">
                            Cancel
                          </button>
                        )}
                        {(user?.roles.includes("admin") || doc.owner_id === user?.id) && (
                          <button onClick={() => handleDelete(doc)} className="text-xs font-medium text-red-600 hover:underline">
                            Delete
                          </button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {previewDoc && <PreviewModal document={previewDoc} onClose={() => setPreviewDoc(null)} />}
    </div>
  );
}

function ImportUrlForm({ onImported }: { onImported: () => void }) {
  const [url, setUrl] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setIsSubmitting(true);
    setError(null);
    try {
      await apiClient.post("/api/documents/import-url", { url, visibility: "org" });
      setUrl("");
      setExpanded(false);
      onImported();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not import that URL.");
    } finally {
      setIsSubmitting(false);
    }
  }

  if (!expanded) {
    return (
      <button
        onClick={() => setExpanded(true)}
        className="text-sm font-medium text-[var(--accent-indigo)] hover:underline"
      >
        + Import a web page instead
      </button>
    );
  }

  return (
    <form onSubmit={handleSubmit} className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 shadow-subtle">
      <h2 className="text-base font-semibold">Import from URL</h2>
      <p className="mt-1 text-xs text-[var(--text-muted)]">
        Fetches a public page and indexes its visible text the same way an uploaded document is indexed.
      </p>
      <div className="mt-3 flex gap-2">
        <input
          type="url"
          required
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          placeholder="https://example.com/handbook/remote-work"
          className="flex-1 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
        />
        <button
          disabled={isSubmitting}
          className="rounded-xl bg-[var(--accent-indigo)] px-4 py-2 text-sm font-medium text-white hover:bg-[var(--accent-indigo-hover)] disabled:opacity-60"
        >
          {isSubmitting ? "Importing…" : "Import"}
        </button>
        <button type="button" onClick={() => setExpanded(false)} className="text-sm text-[var(--text-muted)] hover:underline">
          Cancel
        </button>
      </div>
      {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
    </form>
  );
}

function UploadForm({ departments, onUploaded }: { departments: Department[]; onUploaded: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [visibility, setVisibility] = useState<Visibility>("org");
  const [departmentId, setDepartmentId] = useState("");
  const [tags, setTags] = useState("");
  const [reviewDate, setReviewDate] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!file) {
      setError("Choose a file to upload.");
      return;
    }
    setIsSubmitting(true);
    setError(null);
    try {
      const form = new FormData();
      form.append("file", file);
      form.append("title", title || file.name);
      form.append("visibility", visibility);
      if (visibility === "department" && departmentId) form.append("department_id", departmentId);
      form.append("tags", JSON.stringify(tags.split(",").map((t) => t.trim()).filter(Boolean)));
      if (reviewDate) form.append("review_date", reviewDate);

      await apiClient.post("/api/documents", form);
      setFile(null);
      setTitle("");
      setTags("");
      setReviewDate("");
      if (fileInputRef.current) fileInputRef.current.value = "";
      onUploaded();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Upload failed.");
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 shadow-subtle"
    >
      <h2 className="text-base font-semibold">Upload a document</h2>
      <p className="mt-1 text-xs text-[var(--text-muted)]">PDF, DOCX, TXT, Markdown, or CSV — up to 25 MB.</p>

      <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
        <input
          ref={fileInputRef}
          type="file"
          accept=".pdf,.docx,.txt,.md,.csv,application/pdf,application/vnd.openxmlformats-officedocument.wordprocessingml.document,text/plain,text/markdown,text/csv"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
          className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm file:mr-3 file:rounded-lg file:border-0 file:bg-[var(--accent-indigo)] file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-white"
        />
        <input
          placeholder="Title (defaults to filename)"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
        />
        <select
          value={visibility}
          onChange={(e) => setVisibility(e.target.value as Visibility)}
          className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
        >
          <option value="org">Visible to everyone</option>
          <option value="department">Visible to one department</option>
          <option value="private">Private (only me)</option>
        </select>
        {visibility === "department" && (
          <select
            value={departmentId}
            onChange={(e) => setDepartmentId(e.target.value)}
            required
            className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
          >
            <option value="">Choose a department…</option>
            {departments.map((d) => (
              <option key={d.id} value={d.id}>
                {d.name}
              </option>
            ))}
          </select>
        )}
        <input
          placeholder="Tags (comma separated)"
          value={tags}
          onChange={(e) => setTags(e.target.value)}
          className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
        />
        <label className="flex items-center gap-2 text-xs text-[var(--text-muted)]">
          Review by
          <input
            type="date"
            value={reviewDate}
            onChange={(e) => setReviewDate(e.target.value)}
            className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-1.5 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
          />
        </label>
      </div>

      {error && <p className="mt-3 text-sm text-red-600">{error}</p>}

      <button
        disabled={isSubmitting}
        className="mt-4 rounded-xl bg-[var(--accent-indigo)] px-4 py-2 text-sm font-medium text-white hover:bg-[var(--accent-indigo-hover)] disabled:opacity-60"
      >
        {isSubmitting ? "Uploading…" : "Upload"}
      </button>
    </form>
  );
}

function PreviewModal({ document, onClose }: { document: WorkLoomDocument; onClose: () => void }) {
  const [chunks, setChunks] = useState<{ chunk_id: string; content: string; heading_path: string | null }[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiClient
      .get<{ chunks: typeof chunks }>(`/api/documents/${document.id}/preview`)
      .then((data) => setChunks(data.chunks))
      .catch((err) => setError(err instanceof ApiError ? err.message : "Could not load preview."));
  }, [document.id]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onClick={onClose}>
      <div
        onClick={(e) => e.stopPropagation()}
        className="max-h-[80vh] w-full max-w-2xl overflow-y-auto rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 shadow-card"
      >
        <div className="flex items-start justify-between">
          <div>
            <h3 className="text-lg font-semibold">{document.title}</h3>
            <p className="text-xs text-[var(--text-muted)]">
              Version {document.current_version?.version_number} · {document.current_version?.original_filename}
            </p>
          </div>
          <button onClick={onClose} className="text-sm text-[var(--text-muted)] hover:text-[var(--text-primary)]">
            Close
          </button>
        </div>

        {error && <p className="mt-4 text-sm text-red-600">{error}</p>}
        {!chunks && !error && <p className="mt-4 text-sm text-[var(--text-muted)]">Loading…</p>}

        <div className="mt-4 space-y-4">
          {chunks?.map((c) => (
            <div key={c.chunk_id} className="rounded-xl bg-[var(--bg-sunken)] p-3 text-sm">
              {c.heading_path && <p className="mb-1 text-xs font-medium text-[var(--text-muted)]">{c.heading_path}</p>}
              <p className="whitespace-pre-wrap text-[var(--text-primary)]">{c.content}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
