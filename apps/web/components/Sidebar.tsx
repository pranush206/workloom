"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { visibleNavItems } from "@/lib/nav";
import type { Role } from "@/lib/api-client";
import { ChevronsLeft, ChevronsRight } from "lucide-react";

export function Sidebar({ roles }: { roles: Role[] }) {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(false);
  const items = visibleNavItems(roles);

  return (
    <aside
      className={`flex h-screen shrink-0 flex-col bg-[var(--nav-bg)] transition-[width] duration-200 ${
        collapsed ? "w-16" : "w-64"
      }`}
      aria-label="Primary navigation"
    >
      <div className="flex h-16 items-center justify-between px-4">
        {!collapsed && <span className="text-lg font-semibold text-white">WorkLoom</span>}
        <button
          onClick={() => setCollapsed((c) => !c)}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          className="rounded-lg p-1.5 text-[var(--nav-fg)] transition hover:bg-white/10 hover:text-white"
        >
          {collapsed ? <ChevronsRight size={18} /> : <ChevronsLeft size={18} />}
        </button>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-2 py-2">
        {items.map((item) => {
          const active = pathname?.startsWith(item.href);
          return (
            <Link
              key={item.href}
              href={item.href}
              className={`flex items-center rounded-lg px-3 py-2 text-sm font-medium transition ${
                active ? "bg-[var(--accent-indigo)] text-white" : "text-[var(--nav-fg)] hover:bg-white/10 hover:text-[var(--nav-fg-active)]"
              }`}
              title={collapsed ? item.label : undefined}
            >
              {collapsed ? item.label.slice(0, 2) : item.label}
            </Link>
          );
        })}
      </nav>
    </aside>
  );
}
