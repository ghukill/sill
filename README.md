# sill

A small Python client for driving the [pi](https://github.com/earendil-works/pi-coding-agent) coding agent in RPC mode.

`sill` spawns `pi --mode rpc` as a subprocess, sends JSON commands to it, and hands you back typed events and responses.

## Installation

`sill` requires Python 3.13+ and the `pi` CLI on your `PATH`. It is installed
straight from GitHub.

### Add to a uv project

```bash
uv add git+https://github.com/ghukill/sill
```

Pin to a branch, tag, or commit with `@`:

```bash
uv add git+https://github.com/ghukill/sill@main
```

### Use it without a project (uvx / uv run)

`sill` is a library rather than a command-line tool, so there is no `sill`
command for `uvx` to run. Instead, use `uvx --from` to open a throwaway Python
REPL with `sill` installed:

```bash
uvx --from git+https://github.com/ghukill/sill python
```

Or run a single script with `sill` available:

```bash
uv run --with git+https://github.com/ghukill/sill my_script.py
```

### pip

```bash
pip install git+https://github.com/ghukill/sill
```

## Quickstart

### Send a prompt and read the turn

```python
from sill.core import PiSession

session = PiSession()

session.send_command({"type": "prompt", "message": "What is 2 + 2?"})

# Block until the agent finishes (the agent_end event).
results = session.read_turn()

# The final agent_end event carries every message from the turn.
agent_end = results[-1]
print(agent_end.messages[-1].text)
```

### Run a command and read its response

```python
from sill.core import PiSession

session = PiSession()

cmd_id = session.send_command({"type": "get_state"})

# Block until the response for this command arrives.
results = session.read_response(cmd_id)
response = results[-1]
print(response.success, response.data)
```

### Pick a provider / model

```python
session = PiSession(provider="anthropic", model="claude-sonnet-4-6")
```

### Inspect messages

Each message in a turn is a lightly-typed `AgentMessage`:

```python
for message in session.read_turn()[-1].messages:
    if message.is_assistant:
        print("assistant:", message.text)
        print("thinking:", message.thinking)
        for call in message.tool_calls:
            print("tool call:", call["name"], call["arguments"])
    elif message.is_tool_result:
        print("tool result:", message.text)
```

## How it works

- A background thread reads `pi`'s stdout, parses each JSONL line into a typed
  event or response, and appends it to a thread-safe buffer.
- `read_turn()` blocks until the `agent_end` event and returns everything up to it.
- `read_response(cmd_id)` blocks until the matching command response arrives.

Both reader methods accept an optional `timeout` (seconds).
