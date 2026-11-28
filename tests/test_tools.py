"""Unit tests for the digest tools (no model, no network — urllib mocked)."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from digest_agent import tools  # noqa: E402


class _FakeResponse:
    def __init__(self, payload):
        self._payload = json.dumps(payload).encode()

    def read(self):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _fake_urlopen(request, timeout=30):
    url = request.full_url
    if url.endswith("/releases?per_page=5"):
        return _FakeResponse([{
            "tag_name": "v0.1.24", "name": "Release 0.1.24",
            "published_at": "2026-11-28T00:00:00Z", "body": "Bug fixes",
        }])
    if "/commits?" in url:
        return _FakeResponse([{
            "sha": "abc1234def",
            "commit": {"message": "Fix tool calling\n\nbody",
                       "committer": {"date": "2026-11-28T01:00:00Z"}},
        }])
    raise AssertionError(f"unexpected url {url}")


def test_fetch_repo_activity_parses_releases_and_commits(tmp_path):
    tools.set_output_dir(tmp_path)
    with patch.object(tools.urllib.request, "urlopen", _fake_urlopen):
        raw = tools.fetch_repo_activity("OpenMinion/openminion", days=7)
    data = json.loads(raw)
    assert data["repo"] == "OpenMinion/openminion"
    assert data["releases"][0]["tag"] == "v0.1.24"
    assert data["commits"][0]["sha"] == "abc1234"
    assert data["commits"][0]["message"] == ["Fix tool calling"]


def test_fetch_repo_activity_rejects_bad_repo():
    raw = tools.fetch_repo_activity("not-a-repo", days=7)
    assert "invalid repo" in json.loads(raw)["error"]


def test_save_and_read_digest_roundtrip(tmp_path):
    tools.set_output_dir(tmp_path)
    result = tools.save_digest("digest-2026-11-29.md", "# Digest\n- item")
    assert "Saved digest" in result
    assert (tmp_path / "digest-2026-11-29.md").read_text().startswith("# Digest")
    previous = tools.read_previous_digest()
    assert "item" in previous


def test_save_digest_rejects_path_escape(tmp_path):
    tools.set_output_dir(tmp_path)
    assert "ERROR" in tools.save_digest("../evil.md", "x")
    assert "ERROR" in tools.save_digest("notes.txt", "x")
    assert not (tmp_path / "evil.md").exists()


def test_read_previous_digest_empty(tmp_path):
    tools.set_output_dir(tmp_path)
    assert "No previous digest" in tools.read_previous_digest()
