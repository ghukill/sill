import subprocess
import json

from sill.events import AgentEndEvent, RPCEvent, event_from_dict
from sill.responses import RPCResponse, response_from_dict

proc = subprocess.Popen(
    ["pi", "--mode", "rpc", "--no-session"],
    stdin=subprocess.PIPE,
    stdout=subprocess.PIPE,
    text=True,
)


def send(cmd):
    stdin = proc.stdin
    if stdin is None:
        raise RuntimeError("pi RPC process stdin is unavailable")

    stdin.write(json.dumps(cmd) + "\n")
    stdin.flush()


def read_turn() -> list[RPCEvent]:
    events = []
    stdout = proc.stdout
    if stdout is None:
        raise RuntimeError("pi RPC process stdout is unavailable")

    for line in stdout:
        payload = json.loads(line)

        if payload.get("type") == "response":
            response = response_from_dict(payload)
            if not response.success:
                raise RuntimeError(response.error or response.raw)
            continue

        event = event_from_dict(payload)
        events.append(event)

        if isinstance(event, AgentEndEvent):
            break

    return events


def read_response() -> RPCResponse:
    stdout = proc.stdout
    if stdout is None:
        raise RuntimeError("pi RPC process stdout is unavailable")

    for line in stdout:
        payload = json.loads(line)

        if payload.get("type") != "response":
            continue

        return response_from_dict(payload)

    raise RuntimeError("pi RPC process stdout closed before response")


def talk(message: str) -> str:
    send({"type": "prompt", "message": message})
    events = read_turn()
    end = events[-1]
    if not isinstance(end, AgentEndEvent):
        raise RuntimeError("turn ended without agent_end")
    return end.messages[-1].text
