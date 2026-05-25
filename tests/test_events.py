import json
from pathlib import Path

import pytest

from sill.events import (
    AgentEndEvent,
    AgentStartEvent,
    AutoRetryEndEvent,
    AutoRetryStartEvent,
    CompactionEndEvent,
    CompactionStartEvent,
    ExtensionErrorEvent,
    MessageEndEvent,
    MessageStartEvent,
    MessageUpdateEvent,
    QueueUpdateEvent,
    RPCEvent,
    ToolExecutionEndEvent,
    ToolExecutionStartEvent,
    ToolExecutionUpdateEvent,
    TurnEndEvent,
    TurnStartEvent,
    event_from_dict,
)
from sill.messages import AgentMessage


FIXTURE_DIR = Path(__file__).parent / "fixtures"


def load_simple_turn() -> list[dict]:
    return json.loads((FIXTURE_DIR / "simple_turn.json").read_text())


def load_simple_tool_turn() -> list[dict]:
    return json.loads((FIXTURE_DIR / "simple_tool_turn.json").read_text())


@pytest.mark.parametrize(
    ("payload", "expected_class"),
    [
        ({"type": "agent_start"}, AgentStartEvent),
        ({"type": "agent_end", "messages": []}, AgentEndEvent),
        ({"type": "turn_start"}, TurnStartEvent),
        (
            {
                "type": "turn_end",
                "message": {"role": "assistant", "content": []},
                "toolResults": [
                    {
                        "role": "toolResult",
                        "toolCallId": "call_123",
                        "toolName": "bash",
                        "content": [],
                    }
                ],
            },
            TurnEndEvent,
        ),
        (
            {"type": "message_start", "message": {"role": "user", "content": "hi"}},
            MessageStartEvent,
        ),
        (
            {
                "type": "message_update",
                "message": {"role": "assistant", "content": []},
                "assistantMessageEvent": {"type": "text_delta", "delta": "hi"},
            },
            MessageUpdateEvent,
        ),
        (
            {"type": "message_end", "message": {"role": "assistant", "content": []}},
            MessageEndEvent,
        ),
        (
            {
                "type": "tool_execution_start",
                "toolCallId": "call_123",
                "toolName": "bash",
                "args": {"command": "pwd"},
            },
            ToolExecutionStartEvent,
        ),
        (
            {
                "type": "tool_execution_update",
                "toolCallId": "call_123",
                "toolName": "bash",
                "args": {"command": "pwd"},
                "partialResult": {"content": []},
            },
            ToolExecutionUpdateEvent,
        ),
        (
            {
                "type": "tool_execution_end",
                "toolCallId": "call_123",
                "toolName": "bash",
                "result": {"content": []},
                "isError": False,
            },
            ToolExecutionEndEvent,
        ),
        (
            {"type": "queue_update", "steering": ["a"], "followUp": ["b"]},
            QueueUpdateEvent,
        ),
        ({"type": "compaction_start", "reason": "manual"}, CompactionStartEvent),
        (
            {
                "type": "compaction_end",
                "reason": "threshold",
                "result": None,
                "aborted": True,
                "willRetry": False,
            },
            CompactionEndEvent,
        ),
        (
            {
                "type": "auto_retry_start",
                "attempt": 1,
                "maxAttempts": 3,
                "delayMs": 100,
                "errorMessage": "temporary error",
            },
            AutoRetryStartEvent,
        ),
        (
            {"type": "auto_retry_end", "success": True, "attempt": 1},
            AutoRetryEndEvent,
        ),
        (
            {
                "type": "extension_error",
                "extensionPath": "/tmp/ext.ts",
                "event": "tool_call",
                "error": "boom",
            },
            ExtensionErrorEvent,
        ),
    ],
)
def test_event_from_dict_hydrates_all_documented_event_types(
    payload: dict, expected_class: type[RPCEvent]
) -> None:
    event = event_from_dict(payload)

    assert isinstance(event, expected_class)
    assert getattr(event, "type") == payload["type"]


def test_event_from_dict_preserves_unknown_event_fields() -> None:
    payload = {"type": "agent_start", "futureField": "kept"}
    event = event_from_dict(payload)

    assert event.extra == {"futureField": "kept"}
    assert event.raw == payload
    assert json.loads(event.to_json()) == payload


def test_event_from_dict_requires_known_string_type() -> None:
    with pytest.raises(ValueError, match="type"):
        event_from_dict({})

    with pytest.raises(ValueError, match="Unknown RPC event type"):
        event_from_dict({"type": "not_real"})


def test_simple_turn_fixture_hydrates_message_events() -> None:
    payloads = [item for item in load_simple_turn() if item.get("type") != "response"]
    events = [RPCEvent.from_dict(item) for item in payloads]

    assert isinstance(events[0], AgentStartEvent)
    assert isinstance(events[1], TurnStartEvent)

    user_start = events[2]
    assert isinstance(user_start, MessageStartEvent)
    assert isinstance(user_start.message, AgentMessage)
    assert user_start.message.is_user
    assert user_start.message.text == "Hello!"

    updates = [event for event in events if isinstance(event, MessageUpdateEvent)]
    assert updates
    assert all(isinstance(event.message, AgentMessage) for event in updates)
    assert updates[-1].message.text == "Hello! How can I help?"
    assert updates[-1].message.responseId is not None

    turn_end = next(event for event in events if isinstance(event, TurnEndEvent))
    assert isinstance(turn_end.message, AgentMessage)
    assert turn_end.message.is_assistant
    assert turn_end.message.text == "Hello! How can I help?"
    assert turn_end.toolResults == []

    agent_end = events[-1]
    assert isinstance(agent_end, AgentEndEvent)
    assert agent_end.willRetry is False
    assert [message.role for message in agent_end.messages] == ["user", "assistant"]
    assert agent_end.messages[-1].text == "Hello! How can I help?"


def test_simple_tool_turn_fixture_hydrates_tool_call_flow() -> None:
    payloads = [item for item in load_simple_tool_turn() if item.get("type") != "response"]
    events = [RPCEvent.from_dict(item) for item in payloads]

    tool_call_update = next(
        event
        for event in events
        if isinstance(event, MessageUpdateEvent)
        and event.assistantMessageEvent["type"] == "toolcall_end"
    )
    tool_call = tool_call_update.message.tool_calls[0]

    assert tool_call["type"] == "toolCall"
    assert tool_call["name"] == "bash"
    assert tool_call["arguments"] == {"command": "echo '42'"}
    assert tool_call["id"]
    assert tool_call_update.assistantMessageEvent["toolCall"] == tool_call

    tool_start = next(event for event in events if isinstance(event, ToolExecutionStartEvent))
    tool_updates = [event for event in events if isinstance(event, ToolExecutionUpdateEvent)]
    tool_end = next(event for event in events if isinstance(event, ToolExecutionEndEvent))

    assert tool_start.toolCallId == tool_call["id"]
    assert tool_start.toolName == "bash"
    assert tool_start.args == {"command": "echo '42'"}
    assert len(tool_updates) == 2
    assert tool_updates[-1].toolCallId == tool_call["id"]
    assert tool_updates[-1].partialResult["content"] == [
        {"type": "text", "text": "42\n"}
    ]
    assert tool_end.toolCallId == tool_call["id"]
    assert tool_end.result["content"] == [{"type": "text", "text": "42\n"}]
    assert tool_end.isError is False

    tool_result_message = next(
        event.message
        for event in events
        if isinstance(event, MessageEndEvent) and event.message.is_tool_result
    )
    assert tool_result_message.toolCallId == tool_call["id"]
    assert tool_result_message.toolName == "bash"
    assert tool_result_message.text == "42\n"
    assert tool_result_message.isError is False

    tool_turn_end = next(
        event
        for event in events
        if isinstance(event, TurnEndEvent) and event.message.tool_calls
    )
    assert tool_turn_end.message.stopReason == "toolUse"
    assert tool_turn_end.message.tool_calls == [tool_call]
    assert len(tool_turn_end.toolResults) == 1
    assert tool_turn_end.toolResults[0].is_tool_result
    assert tool_turn_end.toolResults[0].text == "42\n"

    agent_end = events[-1]
    assert isinstance(agent_end, AgentEndEvent)
    assert [message.role for message in agent_end.messages] == [
        "user",
        "assistant",
        "toolResult",
        "assistant",
    ]
    assert agent_end.messages[1].tool_calls == [tool_call]
    assert agent_end.messages[2].is_tool_result
    assert agent_end.messages[2].text == "42\n"
    assert agent_end.messages[3].text == "42"
