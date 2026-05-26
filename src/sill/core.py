import subprocess
import json
import uuid

from typing import TypeAlias

from sill.events import AgentEndEvent, RPCEvent, event_from_dict
from sill.responses import RPCResponse, response_from_dict


RPCResult: TypeAlias = RPCEvent | RPCResponse


class PiSession:
    def __init__(
        self,
        *,
        provider: str | None = None,
        model: str | None = None,
        no_session: bool = True,
        session_dir: str | None = None,
    ):
        self.process = self.start_rpc_process(
            provider=provider,
            model=model,
            no_session=no_session,
            session_dir=session_dir,
        )

    def start_rpc_process(
        self,
        *,
        provider: str | None = None,
        model: str | None = None,
        no_session: bool = True,
        session_dir: str | None = None,
    ):
        cmd = [
            "pi",
            "--mode",
            "rpc",
        ]

        if provider:
            cmd.extend(["--provider", provider])

        if model:
            cmd.extend(["--model", model])

        if no_session and session_dir:
            raise ValueError("Cannot set 'no_session' and 'session_dir'.")
        elif no_session:
            cmd.extend(["--no-session"])
        elif session_dir:
            cmd.extend(["--session-dir", session_dir])

        proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
        )
        return proc

    def send_command(self, cmd: dict, cmd_id: str | None = None):
        stdin = self.process.stdin
        if stdin is None:
            raise RuntimeError("pi RPC process stdin is unavailable")

        # mint id if not passed
        if not cmd_id:
            cmd_id = str(uuid.uuid4())
        cmd["id"] = cmd_id

        stdin.write(json.dumps(cmd) + "\n")
        stdin.flush()

        # TODO: instead of ID, maybe poll for response with matching id?
        return cmd_id

    def read_turn(self) -> list[RPCEvent]:
        events = []
        stdout = self.process.stdout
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

    def read_response(self) -> list[RPCResult]:
        results: list[RPCResult] = []
        stdout = self.process.stdout
        if stdout is None:
            raise RuntimeError("pi RPC process stdout is unavailable")

        for line in stdout:
            payload = json.loads(line)

            if payload.get("type") == "response":
                response = response_from_dict(payload)
                results.append(response)
                return results

            results.append(event_from_dict(payload))

        raise RuntimeError("pi RPC process stdout closed before response")

    def talk(self, message: str) -> str:
        self.send_command({"type": "prompt", "message": message})
        events = self.read_turn()
        end = events[-1]
        if not isinstance(end, AgentEndEvent):
            raise RuntimeError("turn ended without agent_end")
        return end.messages[-1].text
