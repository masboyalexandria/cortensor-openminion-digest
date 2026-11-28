"""CLI: python -m digest_agent [--repos a/b c/d] [--days 7] [--model qwen2.5:1.5b]

Default mode is the hybrid workflow: deterministic GitHub fetches in Python,
then one OpenMinion Agent turn that dedups against the previous digest and
writes the new digest with its tools. --full runs the original all-agent
mode (the agent drives the fetches too); it needs a stronger model.
"""

from __future__ import annotations

import argparse
import sys

from digest_agent.agent import DEFAULT_REPOS, run_digest, run_digest_hybrid
from digest_agent.tools import set_output_dir


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OpenMinion Digest Agent")
    parser.add_argument("--repos", nargs="+", default=DEFAULT_REPOS,
                        help="GitHub repos (owner/name) to watch")
    parser.add_argument("--days", type=int, default=7,
                        help="How many days back to look")
    parser.add_argument("--config", default=None,
                        help="OpenMinion config path (default .openminion/agents.json)")
    parser.add_argument("--model", default=None,
                        help="Model id override, e.g. qwen2.5:1.5b")
    parser.add_argument("--timeout", type=float, default=900,
                        help="Turn timeout in seconds per attempt (default 900)")
    parser.add_argument("--retries", type=int, default=3,
                        help="Hybrid-mode attempts until a valid digest exists")
    parser.add_argument("--full", action="store_true",
                        help="All-agent mode: the agent drives the fetches too")
    parser.add_argument("--output-dir", default="output",
                        help="Directory for digest files")
    args = parser.parse_args(argv)

    set_output_dir(args.output_dir)
    print(f"[digest-agent] repos: {', '.join(args.repos)}  days: {args.days}")
    try:
        if args.full:
            summary = run_digest(
                repos=args.repos, days=args.days,
                config_path=args.config, model=args.model,
                timeout_seconds=args.timeout,
            )
        else:
            summary = run_digest_hybrid(
                repos=args.repos, days=args.days,
                config_path=args.config, model=args.model,
                timeout_seconds=args.timeout, retries=args.retries,
            )
    except Exception as exc:  # noqa: BLE001 - surface any run failure plainly
        print(f"[digest-agent] FAILED: {exc}", file=sys.stderr)
        return 1
    print("[digest-agent] done.")
    print(summary)
    # Verify the artifact: a model may claim success without calling the tool.
    from datetime import date as _date
    from pathlib import Path as _Path
    expected = _Path(args.output_dir).expanduser().resolve() / f"digest-{_date.today().isoformat()}.md"
    if expected.exists() and expected.stat().st_size >= 100:
        print(f"[digest-agent] verified: {expected} ({expected.stat().st_size} bytes)")
        return 0
    print(f"[digest-agent] FAILED: agent claimed success but {expected} is missing or too short",
          file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
