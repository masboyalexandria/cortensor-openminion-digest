# OpenMinion Digest Agent

A small, working agent built with the **OpenMinion 0.1 Python SDK** for
**Cortensor Hackathon #5** ([DoraHacks](https://dorahacks.io/hackathon/2418/detail)).

Every run, the agent watches a list of public GitHub repositories and writes
one dated Markdown digest: what changed in the last 7 days (releases and
commits), without repeating items already covered by the previous digest.

- **Demo video:** https://youtu.be/qAoC4J5_u54
- **BUIDL:** https://dorahacks.io/build/53519

- **Default repos watched:** `OpenMinion/openminion`,
  `cortensor/installer`, `OpenMinion/openminion-examples`
- **Model:** local Ollama (`qwen2.5:1.5b`) — no API key, no cloud cost.
  Any OpenAI-compatible provider works via the OpenMinion config.
  (First tried `llama3.2:1b`, then `qwen2.5:3b`: the 1B model refused the
  workflow outright, and the 3B model generates at ~0.8 tok/s on this CPU —
  too slow for the SDK's multi-phase loop. See SUBMISSION.md.)
- **Output:** `output/digest-YYYY-MM-DD.md`

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 1. Install Ollama (https://ollama.com) and pull the model
#    NOTE: on this VM, install Ollama under ~/.local/ollama (persistent)
#    instead of /usr/local — /usr/local is wiped on VM restart.
#    A copy of the installer tarball is kept in .tools/ for reinstalls.
ollama pull qwen2.5:1.5b

# 2. Write the OpenMinion config pointing at local Ollama
bash scripts/setup_ollama.sh

# 3. Run one digest
python -m digest_agent

# 4. Run the tests (includes an offline end-to-end run of the real
#    OpenMinion Agent loop against a local stub model server)
python -m pytest tests/ -q
```

Options:

```bash
python -m digest_agent --repos OpenMinion/openminion cortensor/installer \
    --days 7 --output-dir output --model qwen2.5:1.5b
```

## How it works

Three tools, all registered with `@tool` from the OpenMinion SDK:

| Tool | What it does |
| --- | --- |
| `fetch_repo_activity(repo, days=7)` | Reads the public GitHub API (no auth): latest releases + recent commits. |
| `read_previous_digest()` | Reads the most recent digest in the output dir, so repeats are skipped. |
| `save_digest(filename, markdown)` | Writes only `digest-YYYY-MM-DD.md` files inside the output dir. |

The agent (`src/digest_agent/agent.py`) runs one turn per digest: fetch each
repo, read the previous digest, write the new digest, reply with a short
summary. Tool calls are auto-approved by a callback because the tools are
bounded: read-only public fetches plus writes to one filename pattern in one
directory. Each attempt gets a fresh `session_id`: the runtime persists turns
per session, so reusing one makes retries repeat the first attempt's outcome
instead of sampling independently.

Two modes: the default is hybrid — the GitHub fetches run deterministically
in Python and the agent does the dedup + write step. `--full` lets the agent
drive the fetches too. The demo video used `--full` (real run 19, 28 Nov
2026): the agent fetched both repos, read the previous digest, saved a
15-character digest that the `save_digest` guard rejected as too short, then
corrected itself and saved the real 214-byte digest. The turn then timed out
in finalization, after the file was written — the file, not the turn's clean
return, is the success criterion.

## Building Blocks Tested

See [SUBMISSION.md](SUBMISSION.md) for the full "Building Blocks Tested" and
"What We Learned" notes required by the hackathon.

## Demo video

[YouTube demo (unlisted, silent screen recording)](https://youtu.be/qAoC4J5_u54)
— 67 seconds, shows the agent running end-to-end and the digest it writes.
The rendered file is also in this repo: `demo-digest-agent.mp4`.

## License

MIT. OpenMinion is © its respective owners; this project only depends on the
public `openminion` package.
