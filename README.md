# OpenMinion Digest Agent

A small, working agent built with the **OpenMinion 0.1 Python SDK** for
**Cortensor Hackathon #5** ([DoraHacks](https://dorahacks.io/hackathon/2418/detail)).

Every run, the agent watches a list of public GitHub repositories and writes
one dated Markdown digest: what changed in the last 7 days (releases and
commits), without repeating items already covered by the previous digest.

- **Default repos watched:** `OpenMinion/openminion`,
  `cortensor/installer`, `OpenMinion/openminion-examples`
- **Model:** local Ollama (`llama3.2:1b`) — no API key, no cloud cost.
  Any OpenAI-compatible provider works via the OpenMinion config.
- **Output:** `output/digest-YYYY-MM-DD.md`

## Quick start

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 1. Install Ollama (https://ollama.com) and pull the model
ollama pull llama3.2:1b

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
    --days 7 --output-dir output --model llama3.2:1b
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
directory. A persistent `session_id` (`digest-session`) keeps the run in one
OpenMinion session.

## Building Blocks Tested

See [SUBMISSION.md](SUBMISSION.md) for the full "Building Blocks Tested" and
"What We Learned" notes required by the hackathon.

## Demo video

[YouTube demo (unlisted, silent screen recording)](https://youtu.be/REPLACE-WITH-VIDEO-ID)
— shows the agent running end-to-end and the digest it writes.

## License

MIT. OpenMinion is © its respective owners; this project only depends on the
public `openminion` package.
