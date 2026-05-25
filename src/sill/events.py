"""Dataclasses for pi RPC event payloads."""

from __future__ import annotations

import json
from dataclasses import dataclass, field, fields
from typing import Literal, TypeAlias

from sill.messages import AgentMessage, message_from_dict


CompactionReason: TypeAlias = Literal["manual", "threshold", "overflow"]


@dataclass(frozen=True, slots=True, kw_only=True)
class RPCEvent:
    """Base class for all pi RPC events."""

    extra: dict = field(default_factory=dict)
    raw: dict = field(default_factory=dict)

    def to_json(self) -> str:
        """Return the original JSON payload for this event."""
        return json.dumps(self.raw)

    @classmethod
    def from_dict(cls, payload: dict) -> RPCEvent:
        """Hydrate the appropriate RPC event dataclass from a JSON payload."""
        return event_from_dict(payload)


@dataclass(frozen=True, slots=True, kw_only=True)
class AgentStartEvent(RPCEvent):
    type: Literal["agent_start"] = field(default="agent_start", init=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class AgentEndEvent(RPCEvent):
    messages: list[AgentMessage]
    willRetry: bool | None = None
    type: Literal["agent_end"] = field(default="agent_end", init=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class TurnStartEvent(RPCEvent):
    type: Literal["turn_start"] = field(default="turn_start", init=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class TurnEndEvent(RPCEvent):
    message: AgentMessage
    toolResults: list[AgentMessage]
    type: Literal["turn_end"] = field(default="turn_end", init=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class MessageStartEvent(RPCEvent):
    message: AgentMessage
    type: Literal["message_start"] = field(default="message_start", init=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class MessageUpdateEvent(RPCEvent):
    message: AgentMessage
    assistantMessageEvent: dict
    type: Literal["message_update"] = field(default="message_update", init=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class MessageEndEvent(RPCEvent):
    message: AgentMessage
    type: Literal["message_end"] = field(default="message_end", init=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolExecutionStartEvent(RPCEvent):
    toolCallId: str
    toolName: str
    args: dict
    type: Literal["tool_execution_start"] = field(
        default="tool_execution_start", init=False
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolExecutionUpdateEvent(RPCEvent):
    toolCallId: str
    toolName: str
    args: dict
    partialResult: dict
    type: Literal["tool_execution_update"] = field(
        default="tool_execution_update", init=False
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class ToolExecutionEndEvent(RPCEvent):
    toolCallId: str
    toolName: str
    result: dict
    isError: bool
    type: Literal["tool_execution_end"] = field(default="tool_execution_end", init=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class QueueUpdateEvent(RPCEvent):
    steering: list[str]
    followUp: list[str]
    type: Literal["queue_update"] = field(default="queue_update", init=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class CompactionStartEvent(RPCEvent):
    reason: CompactionReason
    type: Literal["compaction_start"] = field(default="compaction_start", init=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class CompactionEndEvent(RPCEvent):
    reason: CompactionReason
    result: dict | None
    aborted: bool
    willRetry: bool
    errorMessage: str | None = None
    type: Literal["compaction_end"] = field(default="compaction_end", init=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class AutoRetryStartEvent(RPCEvent):
    attempt: int
    maxAttempts: int
    delayMs: int
    errorMessage: str
    type: Literal["auto_retry_start"] = field(default="auto_retry_start", init=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class AutoRetryEndEvent(RPCEvent):
    success: bool
    attempt: int
    finalError: str | None = None
    type: Literal["auto_retry_end"] = field(default="auto_retry_end", init=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class ExtensionErrorEvent(RPCEvent):
    extensionPath: str
    event: str
    error: str
    type: Literal["extension_error"] = field(default="extension_error", init=False)


RPCEventType: TypeAlias = (
    AgentStartEvent
    | AgentEndEvent
    | TurnStartEvent
    | TurnEndEvent
    | MessageStartEvent
    | MessageUpdateEvent
    | MessageEndEvent
    | ToolExecutionStartEvent
    | ToolExecutionUpdateEvent
    | ToolExecutionEndEvent
    | QueueUpdateEvent
    | CompactionStartEvent
    | CompactionEndEvent
    | AutoRetryStartEvent
    | AutoRetryEndEvent
    | ExtensionErrorEvent
)

_EVENT_CLASSES: dict[str, type[RPCEvent]] = {
    "agent_start": AgentStartEvent,
    "agent_end": AgentEndEvent,
    "turn_start": TurnStartEvent,
    "turn_end": TurnEndEvent,
    "message_start": MessageStartEvent,
    "message_update": MessageUpdateEvent,
    "message_end": MessageEndEvent,
    "tool_execution_start": ToolExecutionStartEvent,
    "tool_execution_update": ToolExecutionUpdateEvent,
    "tool_execution_end": ToolExecutionEndEvent,
    "queue_update": QueueUpdateEvent,
    "compaction_start": CompactionStartEvent,
    "compaction_end": CompactionEndEvent,
    "auto_retry_start": AutoRetryStartEvent,
    "auto_retry_end": AutoRetryEndEvent,
    "extension_error": ExtensionErrorEvent,
}


def _message_from_value(value: AgentMessage | dict) -> AgentMessage:
    if isinstance(value, AgentMessage):
        return value
    return message_from_dict(value)


def _messages_from_value(value: list) -> list[AgentMessage]:
    return [_message_from_value(item) for item in value]


def event_from_dict(payload: dict) -> RPCEvent:
    """Hydrate an RPC event dataclass from a decoded JSON object."""
    event_type = payload.get("type")
    if not isinstance(event_type, str):
        raise ValueError("RPC event payload must include a string 'type' field")

    event_class = _EVENT_CLASSES.get(event_type)
    if event_class is None:
        raise ValueError(f"Unknown RPC event type: {event_type!r}")

    init_fields = {item.name for item in fields(event_class) if item.init}
    event_kwargs = {
        name: value
        for name, value in payload.items()
        if name in init_fields and name not in {"type", "extra"}
    }
    extra = {
        name: value
        for name, value in payload.items()
        if name not in init_fields and name != "type"
    }

    payload_extra = payload.get("extra")
    if isinstance(payload_extra, dict):
        extra = {**payload_extra, **extra}

    if "message" in event_kwargs and isinstance(event_kwargs["message"], dict):
        event_kwargs["message"] = message_from_dict(event_kwargs["message"])
    if "messages" in event_kwargs and isinstance(event_kwargs["messages"], list):
        event_kwargs["messages"] = _messages_from_value(event_kwargs["messages"])
    if "toolResults" in event_kwargs and isinstance(event_kwargs["toolResults"], list):
        event_kwargs["toolResults"] = _messages_from_value(event_kwargs["toolResults"])

    event_kwargs["extra"] = extra
    event_kwargs["raw"] = dict(payload)
    return event_class(**event_kwargs)
