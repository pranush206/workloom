# ADR 002: A deterministic coordinator, not a model, routes between agents

Date: 2026-10-26
Status: Accepted

## Context

Section 10 of the product brief asks for "a coordinator to select the appropriate agent or
workflow," and explicitly: "Use multi-agent execution only when the task benefits from it.
Straightforward lookups should use a simple retrieval path." By Stage 4, `/api/ask` needs to serve
two genuinely different capabilities — grounded document Q&A (Knowledge Agent) and project/task
status (Project Agent) — so routing has become a real decision instead of the trivial case it was
in Stage 2–3 (where only one capability existed, so there was nothing to route between).

## Decision

Routing is implemented as plain, inspectable backend logic
(`app/services/project_agent.py::looks_like_project_question`), not an LLM call:

- If the question contains an actual project name from the organization's own `projects` table, or
  one of a small set of project/task keywords ("project", "blocker", "overdue", "my tasks", …), it
  routes to the Project Agent.
- Otherwise it routes to the Knowledge Agent — the Stage 2 retrieval path, unchanged.

Both paths create an `AgentRun` row before any model call and update it when the run finishes
(`app/services/agent_runs.py`), recording which agent was selected, what "tool calls" it made (as a
human-readable log, not hidden reasoning), real token counts from the model provider's own response,
duration, and outcome — this is what the Agent Activity page reads.

## Why not an LLM-based router

- **Determinism and auditability.** A keyword/name match is trivially explainable in the Agent
  Activity log ("matched project name 'Acme Redesign'"); an LLM's routing choice would itself need
  explaining, and could drift between otherwise-identical requests.
- **Cost and latency.** An extra model call to decide "which agent" doubles latency and token spend
  for every question, including the simple ones the brief explicitly says should stay on a simple
  path.
- **Honesty about scope.** With exactly two capabilities, a hand-written classifier is not an
  under-engineered stand-in for a "real" router — it *is* the appropriate amount of machinery. If a
  third, more ambiguous capability is added later (e.g. a true multi-intent request spanning
  documents and projects), this decision should be revisited rather than assumed to still hold.

## Consequences

- Routing mistakes are debuggable by reading one function, not by inspecting a model's hidden
  reasoning.
- A question that's ambiguous between "document about the project" and "status of the project" will
  currently be decided by keyword/name matching alone, which can be wrong in either direction; this
  is a known, documented limitation (see README), not a hidden one.
- Adding a third agent means extending this function (or replacing it with something more
  principled, at which point this ADR should be superseded) — not retraining or re-prompting
  anything.
