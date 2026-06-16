import io
import json
from types import SimpleNamespace

import pytest

from sill.core import PiSession
from sill.events import AgentEndEvent, AgentStartEvent, event_from_dict
from sill.responses import RPCResponse, response_from_dict
from sill.rpc import RPCResultBuffer


def _session_with_process(process: SimpleNamespace) -> PiSession:
    session = PiSession.__new__(PiSession)
    session.pi_rpc_process = process
    return session


def _buffer_with(payloads: list[dict]) -> RPCResultBuffer:
    buffer = RPCResultBuffer()
    for payload in payloads:
        if payload.get("type") == "response":
            buffer.append(response_from_dict(payload))
        else:
            buffer.append(event_from_dict(payload))
    return buffer


def test_read_response_returns_events_then_final_response() -> None:
    session = _session_with_process(SimpleNamespace())
    session.rpc_results_buffer = _buffer_with(
        [
            {"type": "agent_start"},
            {"type": "response", "command": "compact", "success": True},
        ]
    )

    results = session.read_response()

    assert len(results) == 2
    assert isinstance(results[0], AgentStartEvent)
    assert isinstance(results[-1], RPCResponse)
    assert results[-1].command == "compact"
    assert results[-1].success is True


def test_read_response_matches_command_id() -> None:
    session = _session_with_process(SimpleNamespace())
    session.rpc_results_buffer = _buffer_with(
        [
            {"type": "response", "command": "ping", "success": True, "id": "first"},
            {"type": "response", "command": "ping", "success": True, "id": "second"},
        ]
    )

    results = session.read_response("second")

    assert results[-1].id == "second"
    # The unmatched leading response is consumed alongside the match.
    assert len(results) == 2


def test_read_turn_returns_events_until_agent_end() -> None:
    session = _session_with_process(SimpleNamespace())
    session.rpc_results_buffer = _buffer_with(
        [
            {"type": "response", "command": "prompt", "success": True},
            {"type": "agent_start"},
            {
                "type": "agent_end",
                "messages": [{"role": "assistant", "content": "Done"}],
            },
            {"type": "agent_start"},
        ]
    )

    results = session.read_turn()

    assert len(results) == 3
    assert isinstance(results[0], RPCResponse)
    assert isinstance(results[1], AgentStartEvent)
    assert isinstance(results[-1], AgentEndEvent)
    assert results[-1].messages[-1].text == "Done"


def test_read_turn_requires_prompt_response_first() -> None:
    session = _session_with_process(SimpleNamespace())
    session.rpc_results_buffer = _buffer_with(
        [
            {"type": "agent_start"},
            {"type": "agent_end", "messages": []},
        ]
    )

    with pytest.raises(RuntimeError, match="prompt response"):
        session.read_turn()


def test_read_until_raises_when_buffer_closes_before_match() -> None:
    buffer = RPCResultBuffer()
    buffer.append(event_from_dict({"type": "agent_start"}))
    buffer.close()

    with pytest.raises(RuntimeError, match="closed"):
        buffer.read_until(lambda result: isinstance(result, AgentEndEvent))


def test_send_command_writes_json_line_with_id_to_process_stdin() -> None:
    stdin = io.StringIO()
    session = _session_with_process(SimpleNamespace(stdin=stdin))

    cmd_id = session.send_command({"type": "prompt", "message": "Hello"}, cmd_id="req-1")

    assert cmd_id == "req-1"
    assert json.loads(stdin.getvalue()) == {
        "type": "prompt",
        "message": "Hello",
        "id": "req-1",
    }


def test_start_rpc_process_uses_constructor_options(monkeypatch: pytest.MonkeyPatch) -> None:
    popen_calls: list[dict] = []

    class FakePopen:
        def __init__(self, cmd: list[str], **kwargs: object) -> None:
            popen_calls.append({"cmd": cmd, **kwargs})

    monkeypatch.setattr("sill.core.subprocess.Popen", FakePopen)

    session = PiSession(provider="openai", model="gpt-test", no_session=False, session_dir="/tmp/pi-session")

    assert isinstance(session.pi_rpc_process, FakePopen)
    assert popen_calls == [
        {
            "cmd": [
                "pi",
                "--mode",
                "rpc",
                "--provider",
                "openai",
                "--model",
                "gpt-test",
                "--session-dir",
                "/tmp/pi-session",
            ],
            "stdin": -1,
            "stdout": -1,
            "stderr": -1,
            "text": True,
        }
    ]


def test_start_rpc_process_rejects_no_session_with_session_dir(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail_popen(*args: object, **kwargs: object) -> None:
        raise AssertionError("Popen should not be called")

    monkeypatch.setattr("sill.core.subprocess.Popen", fail_popen)

    with pytest.raises(ValueError, match="no_session"):
        PiSession(session_dir="/tmp/pi-session")
