# Cortensor Hackathon #5 — Submission Notes

Project: **OpenMinion Digest Agent**
Repo: https://github.com/masboyalexandria/cortensor-openminion-digest
Demo video: https://youtu.be/REPLACE-WITH-VIDEO-ID (1–5 min, silent screen recording)

## What it does

One useful, repeatable workflow: watch a list of public GitHub repositories
and write a dated Markdown digest of what changed in the last 7 days
(releases + commits), skipping items already covered by the previous digest.
Built on the OpenMinion 0.1 Python SDK (`openminion==0.1.24`), model is local
Ollama `llama3.2:1b` (no API key, no cost). Any OpenAI-compatible provider can
be swapped in through the OpenMinion config file.

Run: `bash scripts/setup_ollama.sh && python -m digest_agent`
Tests: `python -m pytest tests/ -q` — 6 tests, all passing, including an
offline end-to-end run of the real `Agent` loop against a local stub
OpenAI-compatible server.

## Building Blocks Tested

| Building block | Used? | What happened |
| --- | --- | --- |
| Python SDK `Agent` + `@tool` | Yes | Works. `Agent(instructions, tools, config_path, model, session_id)` + `agent.run(prompt)` is the whole surface; `@tool` returns a plain callable, so tools stay unit-testable. |
| Tools (custom) | Yes | Three tools: `fetch_repo_activity`, `read_previous_digest`, `save_digest`. The model called all three in order and saved the digest. |
| Sessions | Yes | Fixed `session_id="digest-session"`; the run stays in one session. |
| Model providers: Ollama | Yes | `openminion setup --provider ollama --model llama3.2:1b` writes a working config; local CPU inference is slow but usable for short turns. |
| Model providers: custom OpenAI-compatible | Yes | Used for the offline test stub (`--provider custom-openai-compatible --base-url http://127.0.0.1:PORT/v1`); requires `OPENAI_COMPATIBLE_API_KEY` to be set even for a no-auth local endpoint. |
| Approval / policy | Yes | Default policy pauses the run for confirmation on the first tool call ("Policy confirmation required"). Passing `approval_callback` to `agent.run()` auto-approves; safe here because the tools are bounded (read-only fetches + one filename pattern in one directory). |
| Memory | Partial | No built-in memory store was used. Dedup memory is implemented explicitly: the agent reads the previous digest file via a tool. |
| Delegation / subagents / skills / tasks | No | Not needed for this workflow; deliberately not added. |
| Cortensor Portal / Gemma4 | No | No access; Portal is optional per the hackathon rules and participants without access are not penalized. |

## What We Learned (actionable feedback for the OpenMinion team)

1. **The runtime makes auxiliary model calls the docs don't mention.**
   One `agent.run()` issues extra requests beyond the main turn: a
   freshness-classification call, a decide-phase `submit_output` call, and
   continuation/finalization calls. A model (or stub) that only answers the
   main turn will see its replies consumed by these phases. Document the
   phases, or add a "simple mode" that skips classification for tool-backed
   runs.
2. **Structured phases require `submit_output` tool calls, not plain JSON.**
   The freshness classifier and decide/finalize phases send a system prompt
   saying "You MUST call `submit_output`". Plain-text JSON replies are
   rejected and retried. The expected payload shapes (Decision:
   `{"mode": "act", ...}`; FinalizationStatus:
   `{"status": "final_answer", "reasoning": ...}`) are only discoverable by
   reading SDK source. Document them.
3. **Custom OpenAI-compatible setup demands a key even for local endpoints.**
   `setup --provider custom-openai-compatible` fails without
   `OPENAI_COMPATIBLE_API_KEY`, even when the endpoint needs no auth. Allow an
   explicit `--no-auth` flag for local dev servers.
4. **The HTTP client breaks on `[::1]` in `NO_PROXY`.**
   With the sandbox default `NO_PROXY` (which contains `[::1]`), every
   provider request fails with `InvalidURL: Invalid port: ':1]'`. Sanitizing
   `NO_PROXY` to `localhost,127.0.0.1` fixes it. The proxy parsing should
   tolerate bracketed IPv6 entries.
5. **The Ollama systemd service has no proxy env, so `ollama pull` fails
   behind an egress proxy** (`tls: first record does not look like a TLS
   handshake`). Running `ollama serve` with the shell's proxy variables set
   fixes it. Worth a note in the Ollama setup docs for proxied environments.
6. **Small local models can drive the loop, but slowly.** `llama3.2:1b` on
   CPU completed the 3-tool workflow; expect multi-minute turns. The SDK
   worked fine with it — no special handling needed.

## Bugs found

None in the SDK that blocked the build. Items 2–4 above are rough edges
(undocumented protocol details and a proxy-parsing failure), reported here
with reproduction steps instead of as GitHub issues since they were found
through the runtime's behavior during this build.
