"""OpenMinion Digest Agent — monitors public GitHub repos and writes a dated digest.

Built for Cortensor Hackathon #5 with the OpenMinion 0.1 Python SDK.
"""

from digest_agent.tools import (
    fetch_repo_activity,
    read_previous_digest,
    save_digest,
)

__all__ = ["fetch_repo_activity", "read_previous_digest", "save_digest"]
