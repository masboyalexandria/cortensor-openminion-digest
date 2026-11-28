"""Offline end-to-end test: the real OpenMinion Agent loop against a local
stub OpenAI-compatible server (no model, no external API key).

The stub plays a fixed script: it issues the tool calls the workflow needs
(fetch activity per repo, read previous digest, save the digest), then a
final text reply. The test asserts the digest file is actually written.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

REPOS = ["OpenMinion/openminion", "cortensor/installer"]
TODAY = date.today().isoformat()
CANNED_MD = (
    "# Test Digest\n\n"
    "## OpenMinion/openminion\n- stub item one: release v0.1.24 noted.\n\n"
    "## cortensor/installer\n- no new activity in the last 7 days.\n"
)


def make_script():
    calls = []
    for repo in REPOS:
        calls.append(("fetch_repo_activity", {"repo": repo, "days": 7}))
    calls.append(("read_previous_digest", {}))
    calls.append(("save_digest", {"filename": f"digest-{TODAY}.md",
                                  "markdown": CANNED_MD}))
    return calls


FRESHNESS_JSON = json.dumps({
    "intent": "build_digest", "domain": "software",
    "time_sensitive": True, "needs_live_data": True,
    "needs_sources": False, "needs_exact_date": True,
    "answer_mode": "browse_then_answer",
    "reason": "Digest covers the last 7 days of public repo activity.",
    "confidence": 0.9,
})


class StubHandler(BaseHTTPRequestHandler):
    script = make_script()
    count = 0
    log_messages = True

    def log_message(self, *args):  # keep test output clean
        pass

    def _send(self, payload):
        body = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _reply(self, message, finish_reason):
        self._send({
            "id": "chatcmpl-stub",
            "object": "chat.completion",
            "created": 0,
            "model": "stub-model",
            "choices": [{"index": 0, "message": message,
                         "finish_reason": finish_reason}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        })

    def _submit_output(self, args):
        self._reply({
            "role": "assistant",
            "content": None,
            "tool_calls": [{
                "id": "call_submit",
                "type": "function",
                "function": {"name": "submit_output",
                             "arguments": json.dumps(args)},
            }],
        }, "tool_calls")

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        StubHandler.count += 1
        try:
            payload = json.loads(body)
            messages = payload.get("messages", [])
        except Exception:  # noqa: BLE001
            messages = []
        if os.environ.get("STUB_LOG"):
            with open(os.environ["STUB_LOG"], "a") as fh:
                fh.write(f"--- request {StubHandler.count}\n")
                for m in messages:
                    role = m.get("role")
                    content = json.dumps(m.get("content"))[:400]
                    extra = ""
                    if m.get("tool_calls"):
                        extra = f" tool_calls={[c['function']['name'] for c in m['tool_calls']]}"
                    if m.get("tool_call_id"):
                        extra = f" tool_call_id={m.get('tool_call_id')}"
                    fh.write(f"[{role}]{extra} {content}\n")
        text = json.dumps(messages)
        # The runtime makes auxiliary structured calls that MUST answer via
        # the submit_output tool, not plain text or real tool calls.
        if "Classify freshness sensitivity" in text:
            self._submit_output(json.loads(FRESHNESS_JSON))
            return
        if "typed finalization status" in text:
            self._submit_output({"status": "final_answer",
                                 "reasoning": "Digest saved."})
            return
        submit_only = (
            "You MUST call `submit_output`" in text
            and "fetch_repo_activity" not in text
        )
        if submit_only:
            # Decide phase (or task structuring): choose act mode so the
            # runtime proceeds to the tool-backed act loop.
            self._submit_output({"mode": "act", "route": "act"})
            return
        # Main act turn: how many tools already executed = number of tool
        # results in the history. Issue the next scripted call, else the
        # final reply.
        done = sum(1 for m in messages if m.get("role") == "tool")
        if done < len(StubHandler.script):
            name, args = StubHandler.script[done]
            self._reply({
                "role": "assistant",
                "content": None,
                "tool_calls": [{
                    "id": f"call_{done}",
                    "type": "function",
                    "function": {"name": name, "arguments": json.dumps(args)},
                }],
            }, "tool_calls")
        else:
            self._reply({"role": "assistant",
                         "content": "Digest saved. 1 repo had new activity."}, "stop")

    def do_GET(self):
        self._send({"object": "list", "data": []})


@pytest.fixture(scope="module")
def stub_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server.server_address[1]
    server.shutdown()


def test_agent_end_to_end_offline(tmp_path, stub_server):
    venv_python = str(ROOT / ".venv" / "bin" / "python")
    config = tmp_path / "agents.json"
    out_dir = tmp_path / "output"
    out_dir.mkdir()

    # Point OpenMinion at the stub as a custom OpenAI-compatible provider.
    # The stub needs no auth; a dummy key satisfies the setup credential check.
    # NOTE: the runtime's HTTP client chokes on the "[::1]" entry in the
    # sandbox NO_PROXY (InvalidURL "Invalid port: ':1]'"), so sanitize it.
    import os
    clean_env = dict(os.environ, OPENAI_COMPATIBLE_API_KEY="stub-dummy-key",
                     NO_PROXY="localhost,127.0.0.1",
                     no_proxy="localhost,127.0.0.1")
    setup_env = clean_env
    setup = subprocess.run(
        [str(ROOT / ".venv" / "bin" / "openminion"), "--config", str(config),
         "setup", "--provider", "custom-openai-compatible",
         "--api-format", "openai-compatible",
         "--base-url", f"http://127.0.0.1:{stub_server}/v1",
         "--model", "stub-model", "--no-chat"],
        capture_output=True, text=True, timeout=120, env=setup_env)
    assert setup.returncode == 0, setup.stdout + setup.stderr
    assert config.exists()

    StubHandler.count = 0
    env = dict(clean_env, PYTHONPATH=str(ROOT / "src"))
    run = subprocess.run(
        [venv_python, "-m", "digest_agent",
         "--repos", *REPOS, "--days", "7",
         "--config", str(config), "--output-dir", str(out_dir),
         "--full", "--timeout", "300"],
        capture_output=True, text=True, timeout=300, cwd=tmp_path, env=env)
    assert run.returncode == 0, run.stdout + run.stderr

    digest = out_dir / f"digest-{TODAY}.md"
    assert digest.exists(), f"digest missing; stdout={run.stdout} stderr={run.stderr}"
    assert digest.read_text() == CANNED_MD
    assert "Digest saved" in run.stdout
    # The runtime also makes auxiliary model calls (freshness classifier,
    # continuation prompts), so the stub sees more requests than tool calls.
    assert StubHandler.count >= len(StubHandler.script) + 1
