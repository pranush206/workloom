"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { apiClient, ApiError, ExpertMatchItem, PersonItem } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";

export default function PeoplePage() {
  const { user } = useAuth();
  const [people, setPeople] = useState<PersonItem[]>([]);
  const [search, setSearch] = useState("");
  const [skillQuery, setSkillQuery] = useState("");
  const [experts, setExperts] = useState<ExpertMatchItem[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (q?: string) => {
    try {
      const path = q ? `/api/people?search=${encodeURIComponent(q)}` : "/api/people";
      setPeople(await apiClient.get<PersonItem[]>(path));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not load the directory.");
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function searchExperts(e: FormEvent) {
    e.preventDefault();
    if (!skillQuery.trim()) {
      setExperts(null);
      return;
    }
    try {
      setExperts(await apiClient.get<ExpertMatchItem[]>(`/api/people/experts?skill=${encodeURIComponent(skillQuery)}`));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not search experts.");
    }
  }

  const me = people.find((p) => p.id === user?.id);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">People</h1>
        <p className="mt-1 text-sm text-[var(--text-secondary)]">
          Searchable directory with self-reported skills and verified project ownership.
        </p>
      </div>

      {error && <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}</div>}

      {me && <MySkillsEditor person={me} onChanged={() => load(search)} />}

      <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 shadow-subtle">
        <h2 className="text-base font-semibold">Find an expert</h2>
        <form onSubmit={searchExperts} className="mt-2 flex gap-2">
          <input
            value={skillQuery}
            onChange={(e) => setSkillQuery(e.target.value)}
            placeholder="e.g. React, GDPR, payroll"
            className="flex-1 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-2 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
          />
          <button className="rounded-xl bg-[var(--accent-indigo)] px-4 py-2 text-sm font-medium text-white hover:bg-[var(--accent-indigo-hover)]">
            Search
          </button>
        </form>
        {experts !== null && (
          <div className="mt-3 space-y-2">
            {experts.length === 0 ? (
              <p className="text-sm text-[var(--text-muted)]">No one has self-reported that skill yet.</p>
            ) : (
              experts.map((e) => (
                <div key={e.person.id} className="rounded-lg bg-[var(--bg-sunken)] px-3 py-2 text-sm">
                  <span className="font-medium">{e.person.full_name}</span>{" "}
                  <span className="text-xs text-[var(--text-muted)]">— matched skill: "{e.matched_skill}"</span>
                </div>
              ))
            )}
          </div>
        )}
      </section>

      <div className="flex items-center justify-between">
        <h2 className="text-base font-semibold">Directory</h2>
        <input
          value={search}
          onChange={(e) => {
            setSearch(e.target.value);
            load(e.target.value);
          }}
          placeholder="Search by name…"
          className="w-64 rounded-xl border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-1.5 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
        />
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {people.map((p) => (
          <div key={p.id} className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-5 shadow-subtle">
            <div className="flex h-10 w-10 items-center justify-center rounded-full bg-[var(--accent-indigo)] text-sm font-semibold text-white">
              {p.full_name.slice(0, 2).toUpperCase()}
            </div>
            <h3 className="mt-2 text-sm font-semibold">{p.full_name}</h3>
            <p className="text-xs text-[var(--text-muted)]">{p.title || p.email}</p>
            {p.department_names.length > 0 && (
              <p className="mt-1 text-xs text-[var(--text-secondary)]">{p.department_names.join(", ")}</p>
            )}
            {p.skills.length > 0 && (
              <div className="mt-2 flex flex-wrap gap-1">
                {p.skills.map((s) => (
                  <span key={s} className="rounded-full bg-[var(--bg-sunken)] px-2 py-0.5 text-[10px] text-[var(--text-muted)]">
                    {s}
                  </span>
                ))}
              </div>
            )}
            {p.owned_projects.length > 0 && (
              <p className="mt-2 text-xs text-[var(--text-secondary)]">Owns: {p.owned_projects.map((proj) => proj.name).join(", ")}</p>
            )}
            {p.assigned_task_count > 0 && (
              <p className="mt-0.5 text-xs text-[var(--text-muted)]">{p.assigned_task_count} task(s) assigned</p>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

function MySkillsEditor({ person, onChanged }: { person: PersonItem; onChanged: () => void }) {
  const [skills, setSkills] = useState<string[]>(person.skills);
  const [draft, setDraft] = useState("");
  const [isSaving, setIsSaving] = useState(false);

  useEffect(() => setSkills(person.skills), [person.skills]);

  function addSkill() {
    const skill = draft.trim();
    if (skill && !skills.includes(skill)) setSkills([...skills, skill]);
    setDraft("");
  }

  async function save() {
    setIsSaving(true);
    try {
      await apiClient.put("/api/people/me/skills", { skills });
      onChanged();
    } finally {
      setIsSaving(false);
    }
  }

  return (
    <section className="rounded-2xl border border-[var(--border-subtle)] bg-[var(--bg-surface)] p-6 shadow-subtle">
      <h2 className="text-base font-semibold">My skills</h2>
      <p className="mt-1 text-xs text-[var(--text-muted)]">Self-reported — helps colleagues find you as an expert.</p>
      <div className="mt-2 flex flex-wrap gap-1.5">
        {skills.map((s) => (
          <span key={s} className="flex items-center gap-1 rounded-full bg-[var(--bg-sunken)] px-2.5 py-1 text-xs">
            {s}
            <button onClick={() => setSkills(skills.filter((x) => x !== s))} className="text-[var(--text-muted)] hover:text-red-600">
              ×
            </button>
          </span>
        ))}
      </div>
      <div className="mt-3 flex gap-2">
        <input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              addSkill();
            }
          }}
          placeholder="Add a skill and press Enter"
          className="flex-1 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-app)] px-3 py-1.5 text-sm outline-none focus-visible:ring-2 focus-visible:ring-[var(--focus-ring)]"
        />
        <button onClick={addSkill} type="button" className="rounded-lg border border-[var(--border-subtle)] px-3 py-1.5 text-xs font-medium hover:bg-[var(--bg-sunken)]">
          Add
        </button>
        <button
          onClick={save}
          disabled={isSaving}
          className="rounded-lg bg-[var(--accent-indigo)] px-3 py-1.5 text-xs font-medium text-white hover:bg-[var(--accent-indigo-hover)] disabled:opacity-60"
        >
          {isSaving ? "Saving…" : "Save"}
        </button>
      </div>
    </section>
  );
}
