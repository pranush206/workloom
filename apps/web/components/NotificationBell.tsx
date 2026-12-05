"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Bell } from "lucide-react";
import { apiClient, NotificationItem } from "@/lib/api-client";

export function NotificationBell() {
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const router = useRouter();

  const load = useCallback(async () => {
    try {
      setNotifications(await apiClient.get<NotificationItem[]>("/api/notifications"));
    } catch {
      // Notifications are a convenience; a failed fetch shouldn't break the shell.
    }
  }, []);

  useEffect(() => {
    load();
    const interval = setInterval(load, 30000);
    return () => clearInterval(interval);
  }, [load]);

  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const unreadCount = notifications.filter((n) => !n.is_read).length;

  async function handleClick(n: NotificationItem) {
    if (!n.is_read) {
      await apiClient.post(`/api/notifications/${n.id}/read`);
      load();
    }
    setOpen(false);
    if (n.link) router.push(n.link);
  }

  return (
    <div className="relative" ref={containerRef}>
      <button
        onClick={() => setOpen((v) => !v)}
        aria-label="Notifications"
        className="relative rounded-lg p-2 text-[var(--text-secondary)] transition hover:bg-[var(--bg-sunken)]"
      >
        <Bell size={18} />
        {unreadCount > 0 && (
          <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-[var(--accent-indigo)] px-1 text-[10px] font-semibold text-white">
            {unreadCount > 9 ? "9+" : unreadCount}
          </span>
        )}
      </button>

      {open && (
        <div className="absolute right-0 top-full z-40 mt-2 w-80 overflow-hidden rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] shadow-card">
          <div className="max-h-96 overflow-y-auto">
            {notifications.length === 0 ? (
              <p className="p-4 text-sm text-[var(--text-muted)]">No notifications yet.</p>
            ) : (
              notifications.map((n) => (
                <button
                  key={n.id}
                  onClick={() => handleClick(n)}
                  className={`block w-full border-b border-[var(--border-subtle)] p-3 text-left text-sm last:border-0 hover:bg-[var(--bg-sunken)] ${
                    n.is_read ? "" : "bg-indigo-50/50 dark:bg-indigo-500/10"
                  }`}
                >
                  <p className="font-medium text-[var(--text-primary)]">{n.title}</p>
                  {n.body && <p className="mt-0.5 text-xs text-[var(--text-secondary)]">{n.body}</p>}
                  <p className="mt-1 text-[10px] text-[var(--text-muted)]">{new Date(n.created_at).toLocaleString()}</p>
                </button>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}
