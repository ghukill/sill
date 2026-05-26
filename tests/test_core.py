import io
import json
from types import SimpleNamespace

import pytest

from sill.core import PiSession
from sill.events import AgentEndEvent, AgentStartEvent
from sill.responses import RPCResponse


def _session_with_process(process: SimpleNamespace) -> PiSession:
    session = PiSession.__new__(PiSession)
    session.pi_rpc_process = process
    return session


def _json_lines(payloads: list[dict]) -> str:
    return "".join(json.dumps(payload) + "\n" for payload in payloads)


def test_read_response_returns_events_then_final_response() -> None:
    session = _session_with_process(
        SimpleNamespace(
            stdout=io.StringIO(
                _json_lines(
                    [
                        {"type": "agent_start"},
                        {"type": "response", "command": "compact", "success": True},
                    ]
                )
            )
        )
    )

    results = session.read_response()

    assert len(results) == 2
    assert isinstance(results[0], AgentStartEvent)
    assert isinstance(results[-1], RPCResponse)
    assert results[-1].command == "compact"
    assert results[-1].success is True


def test_read_turn_returns_events_until_agent_end() -> None:
    session = _session_with_process(
        SimpleNamespace(
            stdout=io.StringIO(
                _json_lines(
                    [
                        {"type": "agent_start"},
                        {
                            "type": "agent_end",
                            "messages": [
                                {"role": "assistant", "content": "Done"},
                            ],
                        },
                        {"type": "agent_start"},
                    ]
                )
            )
        )
    )

    events = session.read_turn()

    assert len(events) == 2
    assert isinstance(events[0], AgentStartEvent)
    assert isinstance(events[1], AgentEndEvent)
    assert events[1].messages[-1].text == "Done"


def test_send_command_writes_json_line_to_process_stdin() -> None:
    stdin = io.StringIO()
    session = _session_with_process(SimpleNamespace(stdin=stdin))

    session.send_command({"type": "prompt", "message": "Hello"})

    assert stdin.getvalue() == '{"type": "prompt", "message": "Hello"}\n'


def test_talk_sends_prompt_and_returns_last_agent_message_text() -> None:
    stdin = io.StringIO()
    session = _session_with_process(
        SimpleNamespace(
            stdin=stdin,
            stdout=io.StringIO(
                _json_lines(
                    [
                        {
                            "type": "agent_end",
                            "messages": [
                                {"role": "user", "content": "Hi"},
                                {"role": "assistant", "content": "Hello back"},
                            ],
                        }
                    ]
                )
            ),
        )
    )

    response = session.talk("Hi")

    assert json.loads(stdin.getvalue()) == {"type": "prompt", "message": "Hi"}
    assert response == "Hello back"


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
            "text": True,
        }
    ]


def test_start_rpc_process_rejects_no_session_with_session_dir(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail_popen(*args: object, **kwargs: object) -> None:
        raise AssertionError("Popen should not be called")

    monkeypatch.setattr("sill.core.subprocess.Popen", fail_popen)

    with pytest.raises(ValueError, match="no_session"):
        PiSession(session_dir="/tmp/pi-session")
