"""GitHub Issues integration — WorkLoom's "one project/support system" integration (product spec
section 13). Uses GitHub's official REST API. Public repositories work with zero configuration
(GitHub allows unauthenticated reads at 60 requests/hour per IP); setting GITHUB_TOKEN raises that
limit and allows private repositories the token has access to. Read-only: imports issues as
ProjectTasks, never writes back to GitHub.
"""

import re

import httpx

from app.config import Settings

GITHUB_API_BASE = "https://api.github.com"
_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


class GitHubIntegrationError(Exception):
    pass


class GitHubIssue:
    def __init__(self, repo: str, number: int, title: str, body: str, html_url: str, state: str) -> None:
        self.repo = repo
        self.number = number
        self.title = title
        self.body = body or ""
        self.html_url = html_url
        self.state = state

    @property
    def external_ref(self) -> str:
        return f"github:{self.repo}#{self.number}"


async def fetch_open_issues(settings: Settings, repo: str, *, limit: int = 50) -> list[GitHubIssue]:
    if not _REPO_RE.match(repo):
        raise GitHubIntegrationError("Repository must be in 'owner/repo' format.")

    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if settings.github_token:
        headers["Authorization"] = f"Bearer {settings.github_token}"

    async with httpx.AsyncClient(timeout=15.0) as client:
        try:
            response = await client.get(
                f"{GITHUB_API_BASE}/repos/{repo}/issues",
                headers=headers,
                params={"state": "open", "per_page": min(limit, 100)},
            )
        except httpx.HTTPError as exc:
            raise GitHubIntegrationError(f"Could not reach GitHub: {exc}") from exc

    if response.status_code == 404:
        raise GitHubIntegrationError(f"Repository '{repo}' was not found (or is private without a configured token).")
    if response.status_code == 403:
        raise GitHubIntegrationError(
            "GitHub rate limit reached. Set GITHUB_TOKEN in your environment to raise the limit, then try again."
        )
    if response.status_code != 200:
        raise GitHubIntegrationError(f"GitHub returned HTTP {response.status_code}.")

    issues = []
    for item in response.json():
        if "pull_request" in item:  # GitHub's issues endpoint also returns PRs; skip them
            continue
        issues.append(
            GitHubIssue(
                repo=repo, number=item["number"], title=item["title"], body=item.get("body") or "",
                html_url=item["html_url"], state=item["state"],
            )
        )
    return issues
