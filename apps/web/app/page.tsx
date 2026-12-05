"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { apiClient } from "@/lib/api-client";
import type { SetupStatus } from "@/lib/api-client";

export default function RootPage() {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiClient
      .get<SetupStatus>("/api/auth/setup-status")
      .then((status) => {
        router.replace(status.is_configured ? "/login" : "/setup");
      })
      .catch(() => {
        setError(
          "Could not reach the WorkLoom API. Make sure the backend is running and NEXT_PUBLIC_API_BASE_URL is set correctly."
        );
      });
  }, [router]);

  return (
    <main className="flex min-h-screen items-center justify-center bg-[var(--bg-app)]">
      {error ? (
        <div className="max-w-md rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 text-center shadow-card">
          <p className="text-sm text-[var(--text-secondary)]">{error}</p>
        </div>
      ) : (
        <p className="text-sm text-[var(--text-muted)]">Loading WorkLoom…</p>
      )}
    </main>
  );
}
