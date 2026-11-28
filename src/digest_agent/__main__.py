"""CLI: python -m digest_agent [--repos a/b c/d] [--days 7] [--model llama3.2:1b]"""

from __future__ import annotations

import argparse
import sys

from digest_agent.agent import DEFAULT_REPOS, run_digest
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
                        help="Model id override, e.g. llama3.2:1b")
    parser.add_argument("--output-dir", default="output",
                        help="Directory for digest files")
    args = parser.parse_args(argv)

    set_output_dir(args.output_dir)
    print(f"[digest-agent] repos: {', '.join(args.repos)}  days: {args.days}")
    try:
        summary = run_digest(
            repos=args.repos, days=args.days,
            config_path=args.config, model=args.model,
        )
    except Exception as exc:  # noqa: BLE001 - surface any run failure plainly
        print(f"[digest-agent] FAILED: {exc}", file=sys.stderr)
        return 1
    print("[digest-agent] done.")
    print(summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
