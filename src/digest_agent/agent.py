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

INSTRUCTIONS = """You are a pipeline operator, not a chat assistant. Do NOT answer
questions in text. Do the steps below with tools, in order:

1. Call fetch_repo_activity once for EACH repository in the user's list.
2. Call read_previous_digest once.
3. Call save_digest once with filename digest-<today>.md and a Markdown
   digest: one section per repository, one line per change, only facts the
   tools returned. Releases ARE activity: if the fetch returned any release,
   list its tag, name and date. Write "No new activity" ONLY as the line for
   a repository that returned zero releases AND zero commits; it is never
   the whole digest. The markdown must be at least 150 characters.
   If save_digest returns an ERROR, call save_digest again immediately with
   the corrected markdown. Do NOT call fetch_repo_activity again: you
   already have the data.
4. Reply with exactly one line: "Saved <filename>: <N> repos had new activity."
   Copy the "Saved digest to ..." text the save_digest tool returned into your
   reply. If you did not call save_digest, do NOT claim the digest was saved.
   Instead, reply with the full digest markdown itself, starting with a
   "# Digest" heading, so it can be saved from your reply.

Decision: for this request always choose mode='act' — the work requires
tools, never a text answer. The tool results ARE the live data, with exact
dates. Call the tools: that is how any freshness requirement is satisfied.
Never refuse for missing live data; the data is in the tools.

Use only the three tools provided. Never browse the web. Never write files
except through save_digest. Start working immediately; do not ask questions.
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


HYBRID_INSTRUCTIONS = """You are the Digest Agent's writer. Do NOT answer questions in
text. Your only job this turn:

1. Call read_previous_digest once, so you know what was already covered.
2. Call save_digest once with the filename the user gives you and a Markdown
   digest built ONLY from the repository data in the user's message:
   one section per repository, one line per change (releases, commits).
   Releases ARE activity: if the data lists any release, list its tag, name
   and date. Write "No new activity" ONLY as the line for a repository with
   zero releases AND zero commits; it is never the whole digest. The
   markdown must be at least 150 characters.
   If save_digest returns an ERROR, call save_digest again immediately with
   the corrected markdown. Do NOT fetch anything again: the data is in the
   user's message.
   Mark items from the previous digest as "seen before"; do not repeat them.
3. Reply with exactly one line: "Saved <filename>."
   If you did not call save_digest, do NOT claim the digest was saved.
   Instead, reply with the full digest markdown itself, starting with a
   "# Digest" heading, so it can be saved from your reply.

Decision: for this request always choose mode='act' — the work requires
tools, never a text answer. The repository data in the user message and the
tool results ARE the live data, with exact dates. Call the tools: that is
how any freshness requirement is satisfied. Never refuse for missing live
data; the data is in the tools.

Use only the two tools provided. Never browse the web. Never write files
except through save_digest. Start working immediately.
"""


def _text_digest(text: str, repos: list[str]) -> str | None:
    """Extract a digest markdown from the agent's plain-text reply.

    Small local models sometimes return the digest as text instead of
    emitting the save_digest tool call. If the reply contains a Markdown
    section (from the first '# ...' line onward) that is substantial and
    mentions one of the watched repos, return it so the caller can persist
    the agent's own words verbatim.
    """
    lines = (text or "").splitlines()
    start = next((i for i, line in enumerate(lines) if line.startswith("#")), None)
    if start is None:
        return None
    candidate = "\n".join(lines[start:]).strip()
    if len(candidate) < 100:
        return None
    if not any(repo.split("/")[0] in candidate or repo in candidate for repo in repos):
        return None
    return candidate


def run_digest_hybrid(
    repos: list[str] | None = None,
    days: int = 7,
    config_path: str | Path | None = None,
    model: str | None = None,
    timeout_seconds: float = 900,
    retries: int = 3,
) -> str:
    """Run the digest workflow with deterministic fetch + model-backed save.

    Small local models struggle with the SDK's multi-step decide/act loop
    when they must also drive the data gathering. So the data gathering
    (public GitHub API fetches) runs deterministically in Python, and the
    OpenMinion Agent does the reasoning: dedup against the previous digest
    (via its read_previous_digest tool) and writing the new digest (via its
    save_digest tool). Retries until the digest file exists and is non-trivial.
    """
    from datetime import date as _date

    import digest_agent.tools as _tools
    from digest_agent.tools import read_previous_digest, save_digest

    repos = repos or DEFAULT_REPOS
    today = _date.today().isoformat()
    filename = f"digest-{today}.md"

    # Deterministic data gathering (same @tool functions the agent uses),
    # compacted to a short text form so the small local model gets a short
    # prompt: one line per release/commit, no bodies.
    import json as _json

    def _compact(raw: str) -> str:
        try:
            data = _json.loads(raw)
        except Exception:  # noqa: BLE001
            return raw[:1500]
        lines = [f"Repo: {data.get('repo')}"]
        releases = data.get("releases")
        if isinstance(releases, list):
            for rel in releases[:3]:
                lines.append(
                    f"Release: {rel.get('tag')} ({rel.get('published_at', '')[:10]}) "
                    f"{rel.get('name') or ''}"
                )
        elif isinstance(releases, dict):
            lines.append(f"Releases error: {releases.get('error')}")
        commits = data.get("commits")
        if isinstance(commits, list):
            for commit in commits[:5]:
                message = (commit.get("message") or [""])[0]
                lines.append(
                    f"Commit {commit.get('sha')} ({(commit.get('date') or '')[:10]}): "
                    f"{message[:100]}"
                )
        elif isinstance(commits, dict):
            lines.append(f"Commits error: {commits.get('error')}")
        if len(lines) == 1:
            lines.append("No releases or commits in the last 7 days.")
        return "\n".join(lines)

    chunks = []
    for repo in repos:
        chunks.append(_compact(fetch_repo_activity(repo, days=days)))
    fetched = "\n\n".join(chunks)

    prompt = (
        f"Write the digest file {filename} for {today}. "
        f"Repositories: {', '.join(repos)}. Days back: {days}.\n\n"
        f"Repository activity (one line per item):\n{fetched}"
    )

    cfg = Path(config_path) if config_path else DEFAULT_CONFIG
    if not cfg.exists():
        raise FileNotFoundError(
            f"OpenMinion config not found at {cfg}. Run scripts/setup_ollama.sh first."
        )
    last_error = ""
    for attempt in range(1, retries + 1):
        # Fresh session per attempt: the runtime persists turns per
        # session_id, so reusing one makes retries repeat the first
        # attempt's outcome instead of sampling independently. The pid
        # suffix also keeps re-runs of the CLI from resuming a stale
        # session transcript left by an earlier (possibly killed) run.
        try:
            with Agent(
                name="digest-agent",
                instructions=HYBRID_INSTRUCTIONS,
                tools=[read_previous_digest, save_digest],
                config_path=str(cfg),
                model=model,
                session_id=f"digest-session-hybrid-{os.getpid()}-{attempt}",
            ) as agent:
                result = agent.run(prompt, approval_callback=_auto_approve,
                                   timeout_seconds=timeout_seconds)
        except Exception as exc:  # noqa: BLE001 - a timed-out turn may
            # still have written the digest before stalling in finalization.
            # The file is the success criterion, so check it before retrying.
            print(f"[digest-agent] attempt {attempt}: turn ended with {exc}")
            result = None
            last_error = str(exc)
        target = _tools.OUTPUT_DIR / filename
        if target.exists() and target.stat().st_size >= 100:
            return (result.text if result is not None else
                    f"Digest saved to {target} (turn ended early).")
        # Fallback for small local models: they sometimes return the digest
        # as text instead of emitting the save_digest tool call. Persist the
        # agent's own text verbatim (still model-authored content) and say
        # so explicitly, rather than failing the run.
        candidate = _text_digest(result.text if result is not None else "", repos)
        if candidate is not None:
            saved = save_digest(filename, candidate)
            if "Saved digest" in saved:
                print(f"[digest-agent] attempt {attempt}: agent returned the "
                      f"digest as text; persisted verbatim via save_digest.")
                return result.text
        if result is not None:
            last_error = result.text
        print(f"[digest-agent] attempt {attempt}: no valid digest yet, retrying...")
    raise RuntimeError(
        f"Digest file {filename} was not written after {retries} attempts. "
        f"Last agent reply: {last_error}"
    )


def run_digest(
    repos: list[str] | None = None,
    days: int = 7,
    config_path: str | Path | None = None,
    model: str | None = None,
    timeout_seconds: float = 1500,
    retries: int = 3,
) -> str:
    """Run one digest workflow and return the agent's final summary text.

    Retries with a fresh session per attempt until the digest file exists
    and is non-trivial; small local models sometimes refuse (freshness
    classifier) or claim success without calling save_digest.
    """
    import digest_agent.tools as _tools
    from digest_agent.tools import save_digest as _save_digest

    repos = repos or DEFAULT_REPOS
    today = date.today().isoformat()
    filename = f"digest-{today}.md"
    prompt = (
        f"Run the digest pipeline now. Repositories: {', '.join(repos)}. "
        f"Days back: {days}. Output filename: {filename}. "
        "Do the four steps from your instructions, starting with the fetches."
    )
    last_error = ""
    for attempt in range(1, retries + 1):
        # Fresh session per attempt (see run_digest_hybrid).
        try:
            with build_agent(
                config_path=config_path, model=model,
                session_id=f"digest-session-full-{os.getpid()}-{attempt}",
            ) as agent:
                # Default turn timeout is 90s; a small local CPU model needs much
                # longer for the decide + classify + act + finalize calls.
                result = agent.run(prompt, approval_callback=_auto_approve,
                                   timeout_seconds=timeout_seconds)
        except Exception as exc:  # noqa: BLE001 - a timed-out turn may
            # still have written the digest before stalling in finalization.
            print(f"[digest-agent] attempt {attempt}: turn ended with {exc}")
            result = None
            last_error = str(exc)
        target = _tools.OUTPUT_DIR / filename
        if target.exists() and target.stat().st_size >= 100:
            return (result.text if result is not None else
                    f"Digest saved to {target} (turn ended early).")
        candidate = _text_digest(result.text if result is not None else "", repos)
        if candidate is not None:
            saved = _save_digest(filename, candidate)
            if "Saved digest" in saved:
                print(f"[digest-agent] attempt {attempt}: agent returned the "
                      f"digest as text; persisted verbatim via save_digest.")
                return result.text
        if result is not None:
            last_error = result.text
        print(f"[digest-agent] attempt {attempt}: no valid digest yet, retrying...")
    raise RuntimeError(
        f"Digest file {filename} was not written after {retries} attempts. "
        f"Last agent reply: {last_error}"
    )
