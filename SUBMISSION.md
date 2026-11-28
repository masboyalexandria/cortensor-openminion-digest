# Cortensor Hackathon #5 — Submission Notes

Project: **OpenMinion Digest Agent**
Repo: https://github.com/masboyalexandria/cortensor-openminion-digest
Demo video: https://youtu.be/REPLACE-WITH-VIDEO-ID (67 s, silent screen
recording; the rendered file is `demo-digest-agent.mp4` in this repo)

## What it does

One useful, repeatable workflow: watch a list of public GitHub repositories
and write a dated Markdown digest of what changed in the last 7 days
(releases + commits), skipping items already covered by the previous digest.
Built on the OpenMinion 0.1 Python SDK (`openminion==0.1.24`), model is local
Ollama `qwen2.5:1.5b` (no API key, no cost). Any OpenAI-compatible provider can
be swapped in through the OpenMinion config file.

Design note (small-model adaptation): the data gathering — public GitHub API
fetches — runs deterministically in Python, and the OpenMinion Agent does the
reasoning step: dedup against the previous digest via its
`read_previous_digest` tool and writing the new digest via its `save_digest`
tool. The full all-agent mode (the agent drives the fetches too) is kept in
`run_digest()` behind `--full`. On this CPU-only VM the small local models
struggle with it, but the demo run (real run 19, 28 Nov 2026, `--full`,
`qwen2.5:1.5b`) succeeded: fetch ×2, read, a 15-char save rejected by the
guard, a corrected 214-byte save — `output/digest-2026-11-28.md`, listing
OpenMinion v0.1.24/v0.1.23/v0.1.22 and installer v0.0.1-alpha, all facts
verified against the live GitHub API. The turn then timed out in
finalization, after the file was written. See "What We Learned".

Run: `bash scripts/setup_ollama.sh && python -m digest_agent`
Tests: `python -m pytest tests/ -q` — 7 tests, all passing, including an
offline end-to-end run of the real `Agent` loop against a local stub
OpenAI-compatible server.

## Building Blocks Tested

| Building block | Used? | What happened |
| --- | --- | --- |
| Python SDK `Agent` + `@tool` | Yes | Works. `Agent(instructions, tools, config_path, model, session_id)` + `agent.run(prompt)` is the whole surface; `@tool` returns a plain callable, so tools stay unit-testable. |
| Tools (custom) | Yes | Three tools: `fetch_repo_activity`, `read_previous_digest`, `save_digest`. The model called all three in order and saved the digest. |
| Sessions | Yes | The runtime persists turns per `session_id`, so retries must use a fresh id per attempt (here: `digest-session-full-<pid>-<attempt>`); reusing one made all 3 attempts in runs 11–13 return the identical outcome. |
| Model providers: Ollama | Yes | `openminion setup --provider ollama --model qwen2.5:1.5b` writes a working config; local CPU inference is slow but usable for short turns. |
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
6. **Small local models can drive the loop, but slowly — and the smallest
   ones cannot drive it at all.** `llama3.2:1b` on CPU refused the workflow
   twice (freshness refusal, then a bare "I am unable to assist").
   `qwen2.5:0.5b` refused three times with the freshness template.
   `qwen2.5:1.5b` executed tools but repeatedly saved a degenerate 15-byte
   digest ("No new activity") — three separate runs did exactly that — and
   looped re-fetching; `qwen2.5:3b` answered more sensibly but generates at
   ~0.8 tok/s on this CPU, so a full turn takes 30–60 min. The SDK worked
   fine with all three — no special handling needed — but the decide-phase
   structured protocol (`submit_output` with a Decision schema) is demanding
   for ≤1.5B models, and the ~11 auxiliary model calls per turn (freshness
   classifier, decide, continuations, finalization) multiply the cost.
   A "simple mode" with fewer auxiliary calls would help small-model
   builders a lot. This project adapts by fetching deterministically and
   letting the agent do the dedup + write step (see design note above), plus
   a `save_digest` guard (rejects digests under 100 chars) whose error
   message tells the model exactly how to correct itself — that error-driven
   retry is what produced the real digest in run 19.
9. **Sessions persist turns: reusing a `session_id` makes retries repeat
   the first attempt's outcome.** Runs 11–13 (hybrid, 3 attempts each)
   returned byte-identical failures; fresh session ids per attempt (plus a
   pid suffix so CLI re-runs don't resume a stale transcript) made attempts
   independent — run 16 attempt 1 and run 17 attempt 2 then executed tools.
   Document that `session_id` resumes history, or add a `fresh_session`
   option.
10. **A turn can time out after the artifact is already written.** In run
    19 the agent saved the real digest, then kept generating finalize-phase
    calls until the 900s turn timeout fired — and the timeout exception
    propagated, so the CLI reported failure even though the file existed.
    The CLI now treats the file as the success criterion and catches the
    timeout per attempt. The SDK could return a partial result (with the
    tool-call history) instead of raising, so callers can see what the
    turn already did.
7. **The default 60s provider timeout cancels slow local requests.**
   `providers.<name>.timeout_seconds` defaults to 60 for Ollama/OpenAI.
   On CPU, decide-phase requests with ~1400-token prompts routinely exceed
   60s, so the client cancels them (Ollama logs them as 500s) and the turn
   retries or degrades. For local models the default should be much higher,
   or the timeout should be configurable from `openminion setup`.
8. **`/tmp` is a 512 MB tmpfs that fills up and is wiped on restart, and
   `/usr/local` is wiped too.** The Ollama binary installed there vanished
   in a VM restart mid-build (models in `~/.ollama` survived). Keep
   long-running build artifacts under `~/workspace`, not `/tmp`.

## Bugs found

None in the SDK that blocked the build. Items 2–4 above are rough edges
(undocumented protocol details and a proxy-parsing failure), reported here
with reproduction steps instead of as GitHub issues since they were found
through the runtime's behavior during this build.
