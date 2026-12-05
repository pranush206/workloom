"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { apiClient, ApiError } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";

export default function SetupPage() {
  const router = useRouter();
  const { refresh } = useAuth();
  const [form, setForm] = useState({
    organization_name: "",
    admin_full_name: "",
    admin_email: "",
    admin_password: "",
  });
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setIsSubmitting(true);
    try {
      await apiClient.post("/api/auth/setup", form);
      await refresh();
      router.replace("/overview");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Setup failed. Please try again.");
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-[var(--bg-app)] px-4">
      <div className="w-full max-w-md rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-8 shadow-card">
        <h1 className="text-2xl font-semibold tracking-tight">Welcome to WorkLoom</h1>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">
          Let&apos;s set up your company workspace. This runs once, for the first administrator.
        </p>

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          <Field
            label="Company name"
            value={form.organization_name}
            onChange={(v) => setForm({ ...form, organization_name: v })}
            placeholder="Acme Corporation"
            required
          />
          <Field
            label="Your full name"
            value={form.admin_full_name}
            onChange={(v) => setForm({ ...form, admin_full_name: v })}
            placeholder="Jordan Avery"
            required
          />
          <Field
            label="Your work email"
            type="email"
            value={form.admin_email}
            onChange={(v) => setForm({ ...form, admin_email: v })}
            placeholder="jordan@acme.com"
            required
          />
          <Field
            label="Password"
            type="password"
            value={form.admin_password}
            onChange={(v) => setForm({ ...form, admin_password: v })}
            placeholder="At least 10 characters"
            required
            minLength={10}
          />

          {error && <p className="text-sm text-red-600">{error}</p>}

          <button
            type="submit"
            disabled={isSubmitting}
            className="w-full rounded-xl bg-[var(--accent-indigo)] py-2.5 text-sm font-medium text-white transition hover:bg-[var(--accent-indigo-hover)] disabled:opacity-60"
          >
            {isSubmitting ? "Setting up…" : "Create workspace"}
          </button>
        </form>
      </div>
    </main>
  );
}

function Field({
  label,
  value,
  onChange,
  type = "text",
  placeholder,
  required,
  minLength,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  type?: string;
  placeholder?: string;
  required?: boolean;
  minLength?: number;
}) {
  return (
    <label className="block">
      <span className="text-sm font-medium text-[var(--text-primary)]">{label}</span>
      <input
        type={type}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        required={required}
        minLength={minLength}
        className="mt-1 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
      />
    </label>
  );
}
