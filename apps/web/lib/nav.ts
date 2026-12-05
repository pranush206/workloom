import type { Role } from "@/lib/api-client";

export interface NavItem {
  label: string;
  href: string;
  requiresAnyRole?: Role[];
}

export const NAV_ITEMS: NavItem[] = [
  { label: "Overview", href: "/overview" },
  { label: "Ask WorkLoom", href: "/ask" },
  { label: "Knowledge", href: "/knowledge" },
  { label: "Requests & Approvals", href: "/requests" },
  { label: "IT Support", href: "/it-support" },
  { label: "Onboarding", href: "/onboarding" },
  { label: "Projects", href: "/projects" },
  { label: "People", href: "/people" },
  { label: "Agent Activity", href: "/agent-activity" },
  { label: "Administration", href: "/administration", requiresAnyRole: ["admin"] },
];

export function visibleNavItems(roles: Role[]): NavItem[] {
  return NAV_ITEMS.filter((item) => !item.requiresAnyRole || item.requiresAnyRole.some((r) => roles.includes(r)));
}
