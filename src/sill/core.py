import json
import subprocess
import uuid

from sill.events import AgentEndEvent, event_from_dict
from sill.responses import RPCResponse, response_from_dict
from sill.rpc import PiRPCOutputListener, RPCResult


class PiSession:
    def __init__(
        self,
        *,
        provider: str | None = None,
        model: str | None = None,
        no_session: bool = True,
        session_dir: str | None = None,
    ):
        self.rpc_results_buffer: list[RPCResult] = []

        self.pi_rpc_process = self.start_pi_rpc_process(
            provider=provider,
            model=model,
            no_session=no_session,
            session_dir=session_dir,
        )
        self.output_listener = PiRPCOutputListener(
            self.pi_rpc_process,
            out_pipe=self.rpc_results_buffer,
        )
        self.output_listener.start()

    def start_pi_rpc_process(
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
            stderr=subprocess.PIPE,
            text=True,
        )
        return proc

    def send_command(self, cmd: dict, cmd_id: str | None = None):
        stdin = self.pi_rpc_process.stdin
        if stdin is None:
            raise RuntimeError("pi RPC pi_rpc_process stdin is unavailable")

        # mint id if not passed
        if not cmd_id:
            cmd_id = str(uuid.uuid4())
        cmd["id"] = cmd_id

        stdin.write(json.dumps(cmd) + "\n")
        stdin.flush()

        # TODO: instead of ID, maybe poll for response with matching id?
        return cmd_id

    def read_turn(self) -> list[RPCResult]:
        if not self.rpc_results_buffer:
            raise RuntimeError("no RPC results available")

        first_result = self.rpc_results_buffer[0]
        if not (
            isinstance(first_result, RPCResponse)
            and first_result.command == "prompt"
            and first_result.success is True
        ):
            raise RuntimeError("turn did not start with a successful prompt response")

        results: list[RPCResult] = []
        for index, result in enumerate(self.rpc_results_buffer):
            results.append(result)
            if isinstance(result, AgentEndEvent):
                del self.rpc_results_buffer[: index + 1]
                return results

        raise RuntimeError("turn has not completed")

    def read_response(self) -> list[RPCResult]:
        raise NotImplementedError("Needs rework post refactor")
        results: list[RPCResult] = []
        stdout = self.pi_rpc_process.stdout
        if stdout is None:
            raise RuntimeError("pi RPC pi_rpc_process stdout is unavailable")

        for line in stdout:
            payload = json.loads(line)

            if payload.get("type") == "response":
                response = response_from_dict(payload)
                results.append(response)
                return results

            results.append(event_from_dict(payload))

        raise RuntimeError("pi RPC pi_rpc_process stdout closed before response")

    def ping(self):
        """Send simple 'ping' message."""
        return self.send_command({"type": "prompt", "message": "ping"})
