# Local Assistant

A personal assistant that runs on your own machine. It sends requests to local language models through Ollama, calls tools, and stores notes as Markdown in an Obsidian vault.

This is a personal learning project, developed with AI coding tools.

## How it works

1. A request arrives over a WebSocket from the command line or the browser overlay.
2. Simple rules handle clear cases such as `note:` or `search:` without calling a model. Otherwise, a small model classifies the request and the agent picks a model for it.
3. The agent loop lets the model call tools and returns the results to it. It stops after 8 rounds, after a 45-second limit checked between rounds, or when an identical call is repeated.
4. Notes are searched by keyword (ripgrep) and by meaning (embeddings in SQLite with `sqlite-vec`).

## Where to look in the code

| Path | Content |
| --- | --- |
| `daemon/loop/agent.py` | Agent loop and stopping rules |
| `daemon/router/` | Rule-based and model-based routing |
| `daemon/memory/` | Vault access, index and hybrid search |
| `daemon/tools/` | Tool definitions |
| `tests/` | Unit tests, using a fake model provider |

## Setup

Requires Python 3.12+, [uv](https://docs.astral.sh/uv/), [Ollama](https://ollama.com/) and ripgrep. Models and the vault path are set in `daemon/config.toml`.

```bash
./scripts/setup.sh
uv run assistant-daemon
uv run assistant-cli "note: Buy milk"
uv run assistant-cli "search: milk"
```

Run the tests with `uv run pytest`.

## Known limitations

- The assistant does not detect contradictions between notes.
- The model can switch off the confirmation step for shell commands, so the assistant should not be used with untrusted input.
- OCR works on macOS only.
- `prototype/` holds an earlier standalone version. The daemon does not use it.
