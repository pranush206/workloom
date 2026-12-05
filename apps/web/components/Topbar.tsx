"use client";

import { Search, LogOut } from "lucide-react";
import { useAuth } from "@/lib/auth-context";
import { useRouter } from "next/navigation";
import { ThemeToggle } from "@/components/ThemeToggle";
import { NotificationBell } from "@/components/NotificationBell";

export function Topbar() {
  const { user, logout } = useAuth();
  const router = useRouter();

  async function handleLogout() {
    await logout();
    router.replace("/login");
  }

  return (
    <header className="flex h-16 items-center justify-between border-b border-[var(--border-subtle)] bg-[var(--bg-surface)] px-6">
      <label className="flex w-full max-w-md items-center gap-2 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm text-[var(--text-muted)]">
        <Search size={16} />
        <input
          type="search"
          placeholder="Search WorkLoom…"
          className="w-full bg-transparent outline-none placeholder:text-[var(--text-muted)]"
          aria-label="Global search"
        />
      </label>

      <div className="flex items-center gap-3">
        <ThemeToggle />
        <NotificationBell />
        <div className="h-6 w-px bg-[var(--border-subtle)]" />
        <div className="flex items-center gap-2 text-sm">
          <div className="flex h-8 w-8 items-center justify-center rounded-full bg-[var(--accent-indigo)] text-xs font-semibold text-white">
            {user?.full_name?.slice(0, 2).toUpperCase()}
          </div>
          <span className="hidden text-[var(--text-primary)] sm:inline">{user?.full_name}</span>
        </div>
        <button
          onClick={handleLogout}
          aria-label="Sign out"
          className="rounded-lg p-2 text-[var(--text-secondary)] transition hover:bg-[var(--bg-sunken)]"
        >
          <LogOut size={18} />
        </button>
      </div>
    </header>
  );
}
