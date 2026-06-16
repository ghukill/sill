import json
import subprocess
import uuid

from sill.events import AgentEndEvent
from sill.responses import RPCResponse
from sill.rpc import PiRPCOutputListener, RPCResult, RPCResultBuffer


class PiSession:
    def __init__(
        self,
        *,
        provider: str | None = None,
        model: str | None = None,
        no_session: bool = True,
        session_dir: str | None = None,
    ):
        self.rpc_results_buffer = RPCResultBuffer()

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

    def read_turn(self, *, timeout: float | None = None) -> list[RPCResult]:
        """Block until the current agent turn completes.

        Returns every buffered result up to and including the ``agent_end``
        event. The turn is expected to begin with a successful ``prompt``
        response.
        """
        results = self.rpc_results_buffer.read_until(
            lambda result: isinstance(result, AgentEndEvent),
            timeout=timeout,
        )

        first_result = results[0]
        if not (
            isinstance(first_result, RPCResponse)
            and first_result.command == "prompt"
            and first_result.success is True
        ):
            raise RuntimeError("turn did not start with a successful prompt response")

        return results

    def read_response(
        self,
        cmd_id: str | None = None,
        *,
        timeout: float | None = None,
    ) -> list[RPCResult]:
        """Block until a command response is emitted.

        Returns every buffered result up to and including the response. When
        ``cmd_id`` is provided, only a response carrying the matching ``id`` is
        accepted; otherwise the first response encountered is returned.
        """

        def is_target_response(result: RPCResult) -> bool:
            if not isinstance(result, RPCResponse):
                return False
            return cmd_id is None or result.id == cmd_id

        return self.rpc_results_buffer.read_until(is_target_response, timeout=timeout)

    def ping(self):
        """Send simple 'ping' message."""
        return self.send_command({"type": "prompt", "message": "ping"})
