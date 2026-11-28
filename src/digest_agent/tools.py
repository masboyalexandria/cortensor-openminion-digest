"""Tools for the Digest Agent, registered with the OpenMinion 0.1 Python SDK.

All tools are deterministic and side-effect bounded:
- ``fetch_repo_activity`` reads the public GitHub API (no auth, no secrets).
- ``read_previous_digest`` reads only files inside the configured output dir.
- ``save_digest`` writes only ``digest-YYYY-MM-DD.md`` files inside that dir.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from openminion import tool

GITHUB_API = "https://api.github.com"
USER_AGENT = "cortensor-openminion-digest/0.1 (+https://github.com/masboyalexandria/cortensor-openminion-digest)"

# The output directory is set once by the CLI before the agent runs.
OUTPUT_DIR = Path("output")


def set_output_dir(path: str | Path) -> None:
    global OUTPUT_DIR
    OUTPUT_DIR = Path(path)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def _github_get(url: str) -> list | dict:
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return {"error": f"GitHub API HTTP {exc.code} for {url}"}
    except urllib.error.URLError as exc:
        return {"error": f"GitHub API unreachable: {exc.reason}"}


@tool
def fetch_repo_activity(repo: str, days: int = 7) -> str:
    """Fetch recent public activity for a GitHub repo (owner/name).

    Returns the latest releases and commits from the last ``days`` days
    as a JSON string. Uses the unauthenticated public GitHub API.
    """
    repo = repo.strip()
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        return json.dumps({"repo": repo, "error": "invalid repo, expected owner/name"})
    since = (datetime.now(timezone.utc) - timedelta(days=max(1, days))).isoformat()
    releases = _github_get(f"{GITHUB_API}/repos/{repo}/releases?per_page=5")
    commits = _github_get(
        f"{GITHUB_API}/repos/{repo}/commits?since={since}&per_page=10"
    )

    def _release(item: dict) -> dict:
        return {
            "tag": item.get("tag_name"),
            "name": item.get("name"),
            "published_at": item.get("published_at"),
            "body": (item.get("body") or "")[:500],
        }

    def _commit(item: dict) -> dict:
        commit = item.get("commit", {})
        return {
            "sha": (item.get("sha") or "")[:7],
            "date": (commit.get("committer") or {}).get("date"),
            "message": (commit.get("message") or "").splitlines()[0:1],
        }

    payload: dict = {"repo": repo, "since": since}
    payload["releases"] = (
        [_release(r) for r in releases] if isinstance(releases, list) else releases
    )
    payload["commits"] = (
        [_commit(c) for c in commits] if isinstance(commits, list) else commits
    )
    return json.dumps(payload)


@tool
def read_previous_digest() -> str:
    """Read the most recent digest file in the output directory, if any.

    Used to avoid repeating items that were already covered.
    """
    digests = sorted(OUTPUT_DIR.glob("digest-*.md"))
    if not digests:
        return "No previous digest found."
    latest = digests[-1]
    return f"Previous digest ({latest.name}):\n{latest.read_text(encoding='utf-8')}"


@tool
def save_digest(filename: str, markdown: str) -> str:
    """Save a digest as a Markdown file in the output directory.

    ``filename`` must look like ``digest-YYYY-MM-DD.md``; anything else is
    rejected so the agent can only write digest files, nowhere else.
    """
    if not re.fullmatch(r"digest-\d{4}-\d{2}-\d{2}\.md", filename.strip()):
        return "ERROR: filename must be digest-YYYY-MM-DD.md"
    target = OUTPUT_DIR / filename.strip()
    target.write_text(markdown, encoding="utf-8")
    return f"Saved digest to {target}"
