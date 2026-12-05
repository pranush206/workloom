export function PlannedFeature({ title, stage, description }: { title: string; stage: string; description: string }) {
  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center rounded-2xl border border-dashed border-[var(--border-subtle)] bg-[var(--bg-surface)] p-10 text-center">
      <span className="rounded-full bg-[var(--bg-sunken)] px-3 py-1 text-xs font-medium text-[var(--text-muted)]">
        Planned — {stage}
      </span>
      <h1 className="mt-4 text-xl font-semibold tracking-tight">{title}</h1>
      <p className="mt-2 max-w-md text-sm text-[var(--text-secondary)]">{description}</p>
    </div>
  );
}
