# ADR 003: Which integrations, and why these are the testable ones

Date: 2026-10-26
Status: Accepted

## Context

Section 13 of the product brief asks for, incrementally: an OIDC identity provider, one document
source, and one project/support system — each using the official supported API, requesting minimum
necessary permissions, and showing real connection health rather than a fake "connected" badge.

This delivery has no paid or pre-registered credentials for any external service — no OIDC tenant,
no GitHub App, no Slack/Jira/Confluence workspace. Section 2 is explicit that this is an expected,
handled case: "If credentials are missing: Show 'Not configured.' ... Continue implementing and
testing the rest of the platform" — not a reason to skip the integration or fake it.

## Decisions

**OIDC**: implemented as a standards-based flow against any compliant IdP (not a single vendor SDK),
gated on `OIDC_ISSUER`/`OIDC_CLIENT_ID`/`OIDC_CLIENT_SECRET`. Without them, `/api/auth/setup-status`
reports `oidc_available: false` and the login page shows "Not configured" — never a fake "Connected"
state. This one could not be exercised against a live IdP in this delivery (registering an OIDC
client needs a workspace this environment doesn't have); see README for the explicit
implemented-but-unverified caveat.

**Document source — "Import from URL"**, not a SaaS connector (Google Drive, SharePoint, Confluence,
…): every such connector needs OAuth credentials this environment doesn't have, which would make the
integration permanently untestable here. A URL fetch needs no credential to prove it works end to
end, reuses the exact Stage 2 ingestion pipeline (parse → chunk → embed), and is a real, common
source of company knowledge (a public handbook page, a changelog, a status page). It's also the
integration most worth getting the security posture right on, since "fetch a URL a user gives you"
is a classic SSRF vector — see `app/services/ingestion/url_import.py` for the DNS-resolved IP-range
checks, redirect re-validation, and size cap that make this safe to ship, not just functional.

**Project/support system — GitHub Issues**, not Jira/Linear/Asana: GitHub's REST API serves public
repository data with **no authentication at all** (rate-limited to 60 requests/hour/IP), which is
the only option in this list of candidates that is both a genuine project/support system and
actually testable without a credential this environment can't obtain. `GITHUB_TOKEN` is supported
and raises the rate limit or unlocks private repos, following the same "real adapter, optional
credential, honest 'not configured' state" pattern as every other integration in this project — but
nothing about the integration *requires* it to be demonstrated working.

## Consequences

- Two of the three Stage 5 integrations (URL import, GitHub issues) are verified by actually running
  them against the live internet in this delivery — see README Stage 5 notes for what was run and
  what came back.
- OIDC is implemented to spec but carries an honest "not verified against a live IdP" label until
  someone runs it against a real tenant. Do not represent it as "working SSO" without first
  completing that verification yourself.
- Neither "Import from URL" nor "GitHub Issues" is literally named in the product brief's examples
  (Google Drive, Slack, Jira are the implied defaults for an enterprise buyer) — they were chosen
  specifically because they're the ones this delivery could prove, not because they're necessarily
  what a real deployment would pick first. A team with real OAuth app registrations for Google
  Workspace or Jira should treat those as straightforward swaps behind the same adapter pattern
  (`app/services/ingestion/` for sources, `app/services/integrations/` for project/support systems),
  not a redesign.
