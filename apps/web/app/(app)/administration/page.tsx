"use client";

import { FormEvent, useEffect, useState } from "react";
import { apiClient, ApiError, Role } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";

interface Department {
  id: string;
  name: string;
  parent_id: string | null;
}

interface AdminUser {
  id: string;
  email: string;
  full_name: string;
  title: string | null;
  is_active: boolean;
  roles: Role[];
  department_ids: string[];
  managed_department_ids: string[];
}

const ALL_ROLES: Role[] = ["admin", "manager", "employee", "knowledge_editor", "auditor"];

export default function AdministrationPage() {
  const { user } = useAuth();
  const [departments, setDepartments] = useState<Department[]>([]);
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [error, setError] = useState<string | null>(null);

  async function loadAll() {
    try {
      const [depts, allUsers] = await Promise.all([
        apiClient.get<Department[]>("/api/departments"),
        apiClient.get<AdminUser[]>("/api/users"),
      ]);
      setDepartments(depts);
      setUsers(allUsers);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load administration data.");
    }
  }

  useEffect(() => {
    loadAll();
  }, []);

  if (!user?.roles.includes("admin")) {
    return (
      <div className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 text-sm text-[var(--text-secondary)]">
        Administration is restricted to the Administrator role.
      </div>
    );
  }

  return (
    <div className="space-y-8">
      <h1 className="text-2xl font-semibold tracking-tight">Administration</h1>
      {error && <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>}

      <DepartmentsSection departments={departments} onChanged={loadAll} />
      <UsersSection users={users} departments={departments} onChanged={loadAll} />
    </div>
  );
}

interface DepartmentMember {
  user_id: string;
  full_name: string;
  email: string;
  is_manager: boolean;
}

function DepartmentsSection({ departments, onChanged }: { departments: Department[]; onChanged: () => void }) {
  const [name, setName] = useState("");
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<string | null>(null);

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    setIsSubmitting(true);
    setError(null);
    try {
      await apiClient.post("/api/departments", { name });
      setName("");
      onChanged();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create department.");
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 shadow-subtle">
      <h2 className="text-base font-semibold">Departments</h2>
      <p className="mt-1 text-xs text-[var(--text-muted)]">
        Click a department to manage who's its manager — managers automatically become the approver for their team's requests.
      </p>
      <ul className="mt-3 space-y-1 text-sm">
        {departments.length === 0 && <li className="text-[var(--text-muted)]">No departments yet.</li>}
        {departments.map((d) => (
          <li key={d.id}>
            <button
              onClick={() => setExpanded(expanded === d.id ? null : d.id)}
              className="w-full rounded-lg bg-[var(--bg-sunken)] px-3 py-2 text-left hover:bg-[var(--border-subtle)]"
            >
              {d.name}
            </button>
            {expanded === d.id && <DepartmentMembers departmentId={d.id} />}
          </li>
        ))}
      </ul>

      <form onSubmit={handleCreate} className="mt-4 flex gap-2">
        <input
          value={name}
          onChange={(e) => setName(e.target.value)}
          required
          placeholder="New department name"
          className="flex-1 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
        />
        <button
          disabled={isSubmitting}
          className="rounded-xl bg-[var(--accent-indigo)] px-4 py-2 text-sm font-medium text-white hover:bg-[var(--accent-indigo-hover)] disabled:opacity-60"
        >
          Add
        </button>
      </form>
      {error && <p className="mt-2 text-sm text-red-600">{error}</p>}
    </section>
  );
}

function DepartmentMembers({ departmentId }: { departmentId: string }) {
  const [members, setMembers] = useState<DepartmentMember[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    try {
      setMembers(await apiClient.get<DepartmentMember[]>(`/api/departments/${departmentId}/members`));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load members.");
    }
  }

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [departmentId]);

  async function toggleManager(userId: string, isManager: boolean) {
    try {
      await apiClient.patch(`/api/departments/${departmentId}/members/${userId}`, { is_manager: isManager });
      load();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not update member.");
    }
  }

  if (error) return <p className="mt-2 pl-3 text-xs text-red-600">{error}</p>;
  if (!members) return <p className="mt-2 pl-3 text-xs text-[var(--text-muted)]">Loading…</p>;
  if (members.length === 0) return <p className="mt-2 pl-3 text-xs text-[var(--text-muted)]">No members yet — add them from the People list below.</p>;

  return (
    <ul className="mt-2 space-y-1 pl-3">
      {members.map((m) => (
        <li key={m.user_id} className="flex items-center justify-between rounded-lg px-2 py-1.5 text-xs">
          <span>
            {m.full_name} <span className="text-[var(--text-muted)]">({m.email})</span>
          </span>
          <label className="flex items-center gap-1.5">
            <input type="checkbox" checked={m.is_manager} onChange={(e) => toggleManager(m.user_id, e.target.checked)} />
            Manager
          </label>
        </li>
      ))}
    </ul>
  );
}

function UsersSection({
  users,
  departments,
  onChanged,
}: {
  users: AdminUser[];
  departments: Department[];
  onChanged: () => void;
}) {
  const [form, setForm] = useState({
    full_name: "",
    email: "",
    temporary_password: "",
    roles: [] as Role[],
    department_ids: [] as string[],
  });
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function toggleRole(role: Role) {
    setForm((f) => ({
      ...f,
      roles: f.roles.includes(role) ? f.roles.filter((r) => r !== role) : [...f.roles, role],
    }));
  }

  function toggleDepartment(id: string) {
    setForm((f) => ({
      ...f,
      department_ids: f.department_ids.includes(id)
        ? f.department_ids.filter((d) => d !== id)
        : [...f.department_ids, id],
    }));
  }

  async function handleCreate(e: FormEvent) {
    e.preventDefault();
    setIsSubmitting(true);
    setError(null);
    try {
      await apiClient.post("/api/users", {
        full_name: form.full_name,
        email: form.email,
        temporary_password: form.temporary_password,
        roles: form.roles.map((role) => ({ role })),
        department_ids: form.department_ids,
      });
      setForm({ full_name: "", email: "", temporary_password: "", roles: [], department_ids: [] });
      onChanged();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create user.");
    } finally {
      setIsSubmitting(false);
    }
  }

  async function toggleActive(u: AdminUser) {
    try {
      await apiClient.patch(`/api/users/${u.id}`, { is_active: !u.is_active });
      onChanged();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not update user.");
    }
  }

  return (
    <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 shadow-subtle">
      <h2 className="text-base font-semibold">People</h2>

      <div className="mt-3 overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="text-[var(--text-muted)]">
            <tr>
              <th className="py-2 pr-4">Name</th>
              <th className="py-2 pr-4">Email</th>
              <th className="py-2 pr-4">Roles</th>
              <th className="py-2 pr-4">Status</th>
              <th className="py-2"></th>
            </tr>
          </thead>
          <tbody>
            {users.map((u) => (
              <tr key={u.id} className="border-t border-[var(--border-subtle)]">
                <td className="py-2 pr-4">{u.full_name}</td>
                <td className="py-2 pr-4 text-[var(--text-secondary)]">{u.email}</td>
                <td className="py-2 pr-4 text-[var(--text-secondary)]">{u.roles.join(", ") || "employee"}</td>
                <td className="py-2 pr-4">
                  <span className={u.is_active ? "text-[var(--accent-teal)]" : "text-[var(--text-muted)]"}>
                    {u.is_active ? "Active" : "Deactivated"}
                  </span>
                </td>
                <td className="py-2 text-right">
                  <button onClick={() => toggleActive(u)} className="text-xs font-medium text-[var(--accent-indigo)] hover:underline">
                    {u.is_active ? "Deactivate" : "Reactivate"}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <form onSubmit={handleCreate} className="mt-6 space-y-3 border-t border-[var(--border-subtle)] pt-4">
        <h3 className="text-sm font-semibold">Invite a user</h3>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <input
            placeholder="Full name"
            required
            value={form.full_name}
            onChange={(e) => setForm({ ...form, full_name: e.target.value })}
            className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
          />
          <input
            type="email"
            placeholder="Email"
            required
            value={form.email}
            onChange={(e) => setForm({ ...form, email: e.target.value })}
            className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
          />
          <input
            type="text"
            placeholder="Temporary password (10+ chars)"
            required
            minLength={10}
            value={form.temporary_password}
            onChange={(e) => setForm({ ...form, temporary_password: e.target.value })}
            className="rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
          />
        </div>

        <div>
          <p className="text-xs font-medium text-[var(--text-muted)]">Roles</p>
          <div className="mt-1 flex flex-wrap gap-2">
            {ALL_ROLES.map((role) => (
              <label key={role} className="flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] px-2.5 py-1 text-xs">
                <input type="checkbox" checked={form.roles.includes(role)} onChange={() => toggleRole(role)} />
                {role.replace("_", " ")}
              </label>
            ))}
          </div>
        </div>

        {departments.length > 0 && (
          <div>
            <p className="text-xs font-medium text-[var(--text-muted)]">Departments</p>
            <div className="mt-1 flex flex-wrap gap-2">
              {departments.map((d) => (
                <label key={d.id} className="flex items-center gap-1.5 rounded-lg border border-[var(--border-subtle)] px-2.5 py-1 text-xs">
                  <input type="checkbox" checked={form.department_ids.includes(d.id)} onChange={() => toggleDepartment(d.id)} />
                  {d.name}
                </label>
              ))}
            </div>
          </div>
        )}

        {error && <p className="text-sm text-red-600">{error}</p>}

        <button
          disabled={isSubmitting}
          className="rounded-xl bg-[var(--accent-indigo)] px-4 py-2 text-sm font-medium text-white hover:bg-[var(--accent-indigo-hover)] disabled:opacity-60"
        >
          {isSubmitting ? "Creating…" : "Create user"}
        </button>
      </form>
    </section>
  );
}
