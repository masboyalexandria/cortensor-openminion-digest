"""Agent wiring: one OpenMinion Agent run = one digest workflow."""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path

from openminion import Agent

from digest_agent.tools import fetch_repo_activity, read_previous_digest, save_digest

DEFAULT_REPOS = [
    "OpenMinion/openminion",
    "cortensor/installer",
    "OpenMinion/openminion-examples",
]

INSTRUCTIONS = """You are the Digest Agent. Your job, every run:

1. Call fetch_repo_activity for EACH repository in the list the user gives you.
2. Call read_previous_digest once, so you do not repeat items already covered.
3. Write ONE new digest with the save_digest tool, filename digest-<today>.md.
   The digest is Markdown with one section per repository:
   - what changed (releases, notable commits) in the last 7 days,
   - one line per item, no invented details — only what the tools returned.
   If a repository had no activity, say so explicitly instead of inventing news.
   Mark items already covered by the previous digest as "seen before" and do not
   repeat them as new.
4. Reply with a short summary: how many repositories had new activity and the
   path of the digest file you saved.

Rules: only use the three tools provided. Never fetch any other website or API.
Never write files except through save_digest. Keep the digest factual and short.
"""

DEFAULT_CONFIG = Path(".openminion/agents.json")


def build_agent(
    config_path: str | Path | None = None,
    model: str | None = None,
    session_id: str = "digest-session",
) -> Agent:
    """Build the digest Agent bound to an OpenMinion config file."""
    cfg = Path(config_path) if config_path else DEFAULT_CONFIG
    if not cfg.exists():
        raise FileNotFoundError(
            f"OpenMinion config not found at {cfg}. Run scripts/setup_ollama.sh "
            "first (or point --config at a config with a working provider)."
        )
    return Agent(
        name="digest-agent",
        instructions=INSTRUCTIONS,
        tools=[fetch_repo_activity, read_previous_digest, save_digest],
        config_path=str(cfg),
        model=model,
        session_id=session_id,
    )


def _auto_approve(tool_name: str, args: dict, approval_id: str) -> bool:
    """Approve every tool call in this run.

    Safe here because the agent only has three bounded tools: read-only
    public GitHub fetches, reading the previous digest, and writing a
    ``digest-YYYY-MM-DD.md`` file inside the output directory.
    """
    return True


def run_digest(
    repos: list[str] | None = None,
    days: int = 7,
    config_path: str | Path | None = None,
    model: str | None = None,
) -> str:
    """Run one digest workflow and return the agent's final summary text."""
    repos = repos or DEFAULT_REPOS
    today = date.today().isoformat()
    prompt = (
        f"Build today's digest for {today}. Repositories: {', '.join(repos)}. "
        f"Look back {days} days. Save it as digest-{today}.md."
    )
    with build_agent(config_path=config_path, model=model) as agent:
        result = agent.run(prompt, approval_callback=_auto_approve)
    return result.text
