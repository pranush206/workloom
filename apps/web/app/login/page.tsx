"use client";

import { FormEvent, Suspense, useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { apiClient, ApiError, API_BASE, SetupStatus } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";

export default function LoginPage() {
  return (
    <Suspense fallback={null}>
      <LoginForm />
    </Suspense>
  );
}

function LoginForm() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { refresh } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [oidcAvailable, setOidcAvailable] = useState(false);
  const [orgName, setOrgName] = useState<string | null>(null);

  useEffect(() => {
    apiClient.get<SetupStatus>("/api/auth/setup-status").then((s) => {
      setOidcAvailable(s.oidc_available);
      setOrgName(s.organization_name);
    });
    if (searchParams.get("sso_error")) {
      setError("Single sign-on failed. Try again, or sign in with your password.");
    }
  }, [searchParams]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setIsSubmitting(true);
    try {
      await apiClient.post("/api/auth/login", { email, password });
      await refresh();
      router.replace("/overview");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Unable to sign in.");
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-[var(--bg-app)] px-4">
      <div className="w-full max-w-sm rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-8 shadow-card">
        <h1 className="text-2xl font-semibold tracking-tight">{orgName || "WorkLoom"}</h1>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">Sign in to continue.</p>

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          <label className="block">
            <span className="text-sm font-medium">Email</span>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
            />
          </label>
          <label className="block">
            <span className="text-sm font-medium">Password</span>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="mt-1 w-full rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
            />
          </label>

          {error && <p className="text-sm text-red-600">{error}</p>}

          <button
            type="submit"
            disabled={isSubmitting}
            className="w-full rounded-xl bg-[var(--accent-indigo)] py-2.5 text-sm font-medium text-white transition hover:bg-[var(--accent-indigo-hover)] disabled:opacity-60"
          >
            {isSubmitting ? "Signing in…" : "Sign in"}
          </button>
        </form>

        <div className="mt-4 border-t border-[var(--border-subtle)] pt-4">
          {oidcAvailable ? (
            <a
              href={`${API_BASE}/api/auth/oidc/login`}
              className="block w-full rounded-xl border border-[var(--border-subtle)] py-2.5 text-center text-sm font-medium text-[var(--text-primary)] transition hover:bg-[var(--bg-sunken)]"
            >
              Continue with single sign-on
            </a>
          ) : (
            <button
              disabled
              title="Not configured. Set OIDC_ISSUER, OIDC_CLIENT_ID, and OIDC_CLIENT_SECRET to enable single sign-on."
              className="w-full cursor-not-allowed rounded-xl border border-[var(--border-subtle)] py-2.5 text-sm font-medium text-[var(--text-muted)]"
            >
              Single sign-on — Not configured
            </button>
          )}
        </div>
      </div>
    </main>
  );
}
